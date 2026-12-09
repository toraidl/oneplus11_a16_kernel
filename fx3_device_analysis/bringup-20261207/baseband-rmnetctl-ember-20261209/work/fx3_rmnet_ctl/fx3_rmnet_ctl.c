// SPDX-License-Identifier: GPL-2.0-only
/*
 * FX3 RMNET_CTL MHI transport + minimal QMAP control-command handler.
 *
 * History: this file started life as a discard/logging binder for the
 * SDX55M RMNET_CTL channel (chan 109/110): it posted receive buffers and
 * dropped every frame the modem sent.  That left the modem-side control
 * state machine without the ACKs the Qualcomm host stack exchanges on
 * this channel, which correlates with the observed ctnet teardown wedge
 * (qcril WDS calls timing out with rc=-3 after the first teardown).
 *
 * This revision keeps the proven upstream-ABI MHI transport from the
 * stub and adds the control-plane behaviour of the Qualcomm reference
 * stack, adapted to the upstream MHI client ABI used on this device:
 *
 *   transport   ~ datarmnet/core/rmnet_ctl_mhi.c
 *                 (mhi_queue_transfer -> mhi_queue_buf,
 *                  mhi_get_no_free_descriptors -> mhi_get_free_desc_count,
 *                  skb-ownership -> kmalloc'd frames freed in ul_cb)
 *   endpoint    ~ datarmnet/core/rmnet_ctl_client.c, collapsed: this
 *                 module is the only RMNET_CTL client, so the generic
 *                 RCU client registry is replaced by a direct call from
 *                 the DL callback into the handler below.
 *   commands    ~ datarmnet/core/rmnet_qmap.c + dfc_qmap.c semantics for
 *                 the frames the modem can send to a software-QMAP host
 *                 that has not enabled the DFC QMI service:
 *                   - validate cd_bit and pkt_len (else drop, no ACK)
 *                   - QMAP_DFC_IND (11): ACK in-band ONLY (hardened
 *                     stage 1b).  Both 4.19 stock dfc_qmap_handle_ind
 *                     and datarmnet return QMAP_CMD_ACK; 4.19 sends it
 *                     in-band on the data dev.  Stage 1 (ctl ACK)
 *                     proved insufficient on device (rx_dfc_ind=35 =
 *                     tx_ack=35 yet deactivate wedged 128 s) and ctl
 *                     ACKs are now suspected of worse (H1), so IND
 *                     ACKs -- valid and short-frame INVALID alike --
 *                     go only via dev_queue_xmit() on rmnet_mhi0;
 *                     failure counts tx_inband_err and drops.
 *                     Burst grant queue control is still deliberately
 *                     not done; IND tx_info/grant fields are counted
 *                     (rx_ind_txinfo / rx_ind_tx_down / grant bytes) so
 *                     the next run can decide whether stage 2 queue
 *                     control is needed at all.
 *                   - QMAP_DFC_END_MARKER (13) REQUEST: ACK in-band
 *                     ONLY (4.19 sends the confirm in-band via
 *                     rmnet_map_tx_qmap_cmd()).  Short-frame INVALID
 *                     stays on ctl (4.19 send_cmd path for non-IND).
 *                   - QMAP_DFC_CONFIG (10) ACK: record, no reply;
 *                     REQUEST: UNSUPPORTED (vendor default case)
 *                   - QMAP_DFC_QUERY (12) ACK: record, no reply;
 *                     REQUEST: no reply (vendor returns DONE)
 *                   - QMAP_LL_SWITCH(_STATUS) (25/26), POWERSAVE (14)
 *                     and unknown REQUESTs: UNSUPPORTED ACK on ctl
 *                   - short IND/END_MARKER frames: INVALID ACK,
 *                     mirroring the vendor length checks
 *
 * ACK frames are a byte copy of the received frame with cmd_type
 * replaced.  In-band ACKs are queued with dev_queue_xmit() on
 * rmnet_mhi0 (looked up by name per ACK, reference released after
 * xmit -- no cached netdev pointer, so physical-driver unload/reload
 * cannot stale it); ctl ACKs are queued on the RMNET_CTL UL channel
 * with mhi_queue_buf(), exactly as rmnet_qmap_cmd_handler() does
 * with its skb.  UNSUPPORTED/INVALID protocol replies stay on ctl.
 *
 * Counters are exposed read-only at
 * /sys/kernel/debug/fx3_rmnet_ctl/stats.
 */
#include <linux/atomic.h>
#include <linux/debugfs.h>
#include <linux/mod_devicetable.h>
#include <linux/mhi.h>
#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/skbuff.h>

#define RMNET_CTL_MRU		256
#define FX3_RMNET_CTL_DBGFS	"fx3_rmnet_ctl"

/* QMAP control-command protocol (datarmnet/core/rmnet_qmap.h). */
#define QMAP_HDR_LEN		sizeof(struct qmap_hdr)
#define QMAP_CMD_REQUEST	0
#define QMAP_CMD_ACK		1
#define QMAP_CMD_UNSUPPORTED	2
#define QMAP_CMD_INVALID	3

#define QMAP_DFC_CONFIG		10
#define QMAP_DFC_IND		11
#define QMAP_DFC_QUERY		12
#define QMAP_DFC_END_MARKER	13
#define QMAP_DFC_POWERSAVE	14
#define QMAP_LL_SWITCH		25
#define QMAP_LL_SWITCH_STATUS	26

/* Sizes of the vendor dfc_qmap.c payload structs (header included). */
#define FX3_QMAP_DFC_IND_LEN		32
#define FX3_QMAP_END_MARKER_REQ_LEN	20

struct qmap_hdr {
	u8	cd_pad;
	u8	mux_id;
	__be16	pkt_len;
} __aligned(1);

struct qmap_cmd_hdr {
	u8	pad_len:6;
	u8	reserved_bit:1;
	u8	cd_bit:1;
	u8	mux_id;
	__be16	pkt_len;
	u8	cmd_name;
	u8	cmd_type:2;
	u8	reserved:6;
	u16	reserved2;
	__be32	tx_id;
} __aligned(1);

struct fx3_rmnet_ctl_stats {
	atomic64_t rx_pkts;
	atomic64_t rx_invalid;
	atomic64_t rx_err;
	atomic64_t rx_dfc_ind;
	atomic64_t rx_dfc_ind_short;
	atomic64_t rx_end_marker;
	atomic64_t rx_end_marker_short;
	atomic64_t rx_dfc_config_ack;
	atomic64_t rx_dfc_config_req;
	atomic64_t rx_dfc_query_ack;
	atomic64_t rx_dfc_query_req;
	atomic64_t rx_powersave_req;
	atomic64_t rx_ll_req;
	atomic64_t rx_unknown_req;
	atomic64_t rx_other;
	atomic64_t tx_ack;
	atomic64_t tx_unsupported;
	atomic64_t tx_invalid;
	atomic64_t tx_err;
	atomic64_t tx_pkts;
	atomic64_t tx_inband_ack;
	atomic64_t tx_inband_invalid;
	atomic64_t tx_inband_err;
	atomic64_t tx_ctl_fallback;
	atomic64_t rx_ind_txinfo;
	atomic64_t rx_ind_tx_down;
	atomic64_t rx_ind_grant_bytes;
};

struct fx3_rmnet_ctl {
	struct mhi_device *mhi_dev;
	spinlock_t rx_lock;
	spinlock_t tx_lock;
	atomic_t in_reset;
	struct fx3_rmnet_ctl_stats stats;
	struct dentry *dbgfs_dir;
};

/* Queue an ACK copy on the RMNET_CTL UL channel (stage 1 path). */
static void fx3_rmnet_ctl_tx_frame(struct fx3_rmnet_ctl *ctx,
				   const void *data, size_t len, u8 ack_type)
{
	struct mhi_device *mhi_dev = ctx->mhi_dev;
	void *buf;
	int rc;

	buf = kmalloc(len, GFP_ATOMIC);
	if (!buf) {
		atomic64_inc(&ctx->stats.tx_err);
		return;
	}
	memcpy(buf, data, len);
	/* cmd_type occupies the low two bits of byte 5. */
	((u8 *)buf)[5] = (((u8 *)buf)[5] & 0xfc) | (ack_type & 0x03);

	spin_lock_bh(&ctx->tx_lock);
	rc = mhi_queue_buf(mhi_dev, DMA_TO_DEVICE, buf, len, MHI_EOT);
	spin_unlock_bh(&ctx->tx_lock);
	if (rc) {
		kfree(buf);
		atomic64_inc(&ctx->stats.tx_err);
		dev_err_ratelimited(&mhi_dev->dev,
				    "RMNET_CTL tx ack queue failed: %d\n", rc);
		return;
	}
	atomic64_inc(&ctx->stats.tx_pkts);
	if (ack_type == QMAP_CMD_ACK)
		atomic64_inc(&ctx->stats.tx_ack);
	else if (ack_type == QMAP_CMD_UNSUPPORTED)
		atomic64_inc(&ctx->stats.tx_unsupported);
	else if (ack_type == QMAP_CMD_INVALID)
		atomic64_inc(&ctx->stats.tx_invalid);
}

/*
 * Stage 1b: send an ACK in-band on the physical data netdev
 * (rmnet_mhi0, IP_HW0), mirroring 4.19 dfc_qmap_send_inband_ack()
 * which dev_queue_xmit()s the (cmd_type-patched) frame on the real
 * device.  The netdev is looked up by name on every ACK and the
 * reference is dropped right after xmit, so no stale-pointer or
 * unload-order coupling to fx3_mhi_net is introduced; no helper
 * export from fx3_mhi_net is needed.  dev_queue_xmit() consumes
 * the skb in all paths.  Returns 0 on success, negative errno when
 * the netdev is absent or queueing failed; every failure path is
 * counted in tx_inband_err.  Hardened stage 1b: IND and END_MARKER
 * ACKs (including short-IND INVALID, matching 4.19 where IND replies
 * are always in-band) never fall back to the ctl channel -- on-device
 * stage 1 ctl ACKs did not complete teardown and are suspected of
 * worse (H1).  Callers pass allow_ctl_fallback=false for those; a
 * failed in-band attempt is dropped after counting.  END_MARKER
 * short-frame INVALID and CONFIG/QUERY/UNKNOWN replies stay on ctl,
 * matching 4.19 dfc_qmap_send_cmd().
 */
static int fx3_rmnet_ctl_tx_inband(struct fx3_rmnet_ctl *ctx,
				   const void *data, size_t len, u8 ack_type)
{
	struct mhi_device *mhi_dev = ctx->mhi_dev;
	struct net_device *dev;
	struct sk_buff *skb;
	int rc;

	dev = dev_get_by_name(&init_net, "rmnet_mhi0");
	if (!dev) {
		atomic64_inc(&ctx->stats.tx_inband_err);
		return -ENODEV;
	}

	skb = alloc_skb(len, GFP_ATOMIC);
	if (!skb) {
		dev_put(dev);
		atomic64_inc(&ctx->stats.tx_inband_err);
		return -ENOMEM;
	}
	skb_put_data(skb, data, len);
	/* cmd_type occupies the low two bits of byte 5. */
	skb->data[5] = (skb->data[5] & 0xfc) | (ack_type & 0x03);
	skb->protocol = htons(ETH_P_MAP);
	skb->dev = dev;

	rc = dev_queue_xmit(skb);
	dev_put(dev);
	if (rc == NET_XMIT_SUCCESS || rc == NET_XMIT_CN) {
		if (ack_type == QMAP_CMD_ACK)
			atomic64_inc(&ctx->stats.tx_inband_ack);
		else if (ack_type == QMAP_CMD_INVALID)
			atomic64_inc(&ctx->stats.tx_inband_invalid);
		return 0;
	}
	atomic64_inc(&ctx->stats.tx_inband_err);
	dev_err_ratelimited(&mhi_dev->dev,
			    "RMNET_CTL in-band ack xmit failed: %d\n", rc);
	return rc ? rc : -EIO;
}

static void fx3_rmnet_ctl_send_ack(struct fx3_rmnet_ctl *ctx,
				   const void *data, size_t len,
				   u8 ack_type, bool prefer_inband,
				   bool allow_ctl_fallback)
{
	if (prefer_inband &&
	    !fx3_rmnet_ctl_tx_inband(ctx, data, len, ack_type))
		return;
	if (prefer_inband) {
		/* In-band was attempted and failed (already counted in
		 * tx_inband_err).  Hardened stage 1b callers for IND /
		 * END_MARKER pass allow_ctl_fallback=false: drop here,
		 * never ACK those commands on the ctl channel.
		 */
		if (!allow_ctl_fallback)
			return;
		atomic64_inc(&ctx->stats.tx_ctl_fallback);
	}
	fx3_rmnet_ctl_tx_frame(ctx, data, len, ack_type);
}

static void fx3_qmap_cmd_handler(struct fx3_rmnet_ctl *ctx,
				 const void *data, size_t len)
{
	struct mhi_device *mhi_dev = ctx->mhi_dev;
	const struct qmap_cmd_hdr *cmd = data;
	u8 cmd_name;
	u8 cmd_type;

	if (len < sizeof(*cmd) || !cmd->cd_bit ||
	    len != (size_t)ntohs(cmd->pkt_len) + QMAP_HDR_LEN) {
		atomic64_inc(&ctx->stats.rx_invalid);
		dev_info_ratelimited(&mhi_dev->dev,
				     "RMNET_CTL drop invalid len=%zu cd=%u pkt_len=%u\n",
				     len, len >= 1 ? cmd->cd_bit : 0,
				     len >= sizeof(*cmd) ?
				     ntohs(cmd->pkt_len) : 0);
		return;
	}

	cmd_name = cmd->cmd_name;
	cmd_type = cmd->cmd_type;

	if (cmd_name != QMAP_DFC_IND)
		dev_info_ratelimited(&mhi_dev->dev,
				     "RMNET_CTL rx len=%zu cmd=%u type=%u mux=%u tx_id=%08x\n",
				     len, cmd_name, cmd_type, cmd->mux_id,
				     ntohl(cmd->tx_id));

	switch (cmd_name) {
	case QMAP_DFC_IND:
		if (cmd_type != QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_other);
			return;
		}
		if (len < FX3_QMAP_DFC_IND_LEN) {
			/* 4.19: IND replies (incl. INVALID) are always
			 * in-band.  Hardened stage 1b: in-band only, no
			 * ctl fallback (failure counts tx_inband_err).
			 */
			atomic64_inc(&ctx->stats.rx_dfc_ind_short);
			fx3_rmnet_ctl_send_ack(ctx, data, len,
					       QMAP_CMD_INVALID, true, false);
			return;
		}
		/* Vendor: handle_ind returns QMAP_CMD_ACK.  Hardened
		 * stage 1b sends it in-band ONLY (4.19 stock behaviour;
		 * no ctl fallback); grant-based queue control is counted
		 * only in this revision so the next run reveals whether
		 * the modem signalled tx-down / zero grants at teardown.
		 * qmap_dfc_ind payload (offset from frame start):
		 *   flags @17: tx_info_valid=bit0, tx_info=bit1,
		 *              rx_bytes_valid=bit2
		 *   grant @20: __be32 (ignored when tx_info_valid)
		 */
		atomic64_inc(&ctx->stats.rx_dfc_ind);
		if (((const u8 *)data)[17] & 0x01) {
			atomic64_inc(&ctx->stats.rx_ind_txinfo);
			if (!(((const u8 *)data)[17] & 0x02))
				atomic64_inc(&ctx->stats.rx_ind_tx_down);
		} else {
			__be32 grant_be;

			memcpy(&grant_be, (const u8 *)data + 20, sizeof(grant_be));
			atomic64_add(ntohl(grant_be),
				     &ctx->stats.rx_ind_grant_bytes);
		}
		fx3_rmnet_ctl_send_ack(ctx, data, len, QMAP_CMD_ACK,
				       true, false);
		return;
	case QMAP_DFC_END_MARKER:
		if (cmd_type != QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_other);
			return;
		}
		if (len < FX3_QMAP_END_MARKER_REQ_LEN) {
			atomic64_inc(&ctx->stats.rx_end_marker_short);
			fx3_rmnet_ctl_tx_frame(ctx, data, len,
					       QMAP_CMD_INVALID);
			return;
		}
		atomic64_inc(&ctx->stats.rx_end_marker);
		/* 4.19 sends end-marker confirm in-band.  Hardened
		 * stage 1b: in-band ONLY, no ctl fallback.  (Short-frame
		 * INVALID above stays on ctl, per 4.19 send_cmd path.)
		 */
		fx3_rmnet_ctl_send_ack(ctx, data, len, QMAP_CMD_ACK,
				       true, false);
		return;
	case QMAP_DFC_CONFIG:
		if (cmd_type == QMAP_CMD_ACK) {
			atomic64_inc(&ctx->stats.rx_dfc_config_ack);
			return;
		}
		if (cmd_type == QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_dfc_config_req);
			fx3_rmnet_ctl_tx_frame(ctx, data, len,
					       QMAP_CMD_UNSUPPORTED);
			return;
		}
		atomic64_inc(&ctx->stats.rx_other);
		return;
	case QMAP_DFC_QUERY:
		if (cmd_type == QMAP_CMD_ACK) {
			atomic64_inc(&ctx->stats.rx_dfc_query_ack);
			return;
		}
		atomic64_inc(&ctx->stats.rx_dfc_query_req);
		return;
	case QMAP_DFC_POWERSAVE:
		if (cmd_type == QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_powersave_req);
			fx3_rmnet_ctl_tx_frame(ctx, data, len,
					       QMAP_CMD_UNSUPPORTED);
			return;
		}
		atomic64_inc(&ctx->stats.rx_other);
		return;
	case QMAP_LL_SWITCH:
	case QMAP_LL_SWITCH_STATUS:
		if (cmd_type == QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_ll_req);
			fx3_rmnet_ctl_tx_frame(ctx, data, len,
					       QMAP_CMD_UNSUPPORTED);
			return;
		}
		atomic64_inc(&ctx->stats.rx_other);
		return;
	default:
		if (cmd_type == QMAP_CMD_REQUEST) {
			atomic64_inc(&ctx->stats.rx_unknown_req);
			dev_info_ratelimited(&mhi_dev->dev,
					     "RMNET_CTL unsupported cmd=%u len=%zu tx_id=%08x\n",
					     cmd_name, len,
					     ntohl(cmd->tx_id));
			fx3_rmnet_ctl_tx_frame(ctx, data, len,
					       QMAP_CMD_UNSUPPORTED);
			return;
		}
		atomic64_inc(&ctx->stats.rx_other);
		return;
	}
}

static void fx3_rmnet_ctl_refill(struct fx3_rmnet_ctl *ctx, gfp_t gfp, void *reuse)
{
	int n = mhi_get_free_desc_count(ctx->mhi_dev, DMA_FROM_DEVICE);
	int i, rc;

	if (!n && reuse) {
		kfree(reuse);
		return;
	}
	for (i = 0; i < n; i++) {
		void *buf = reuse ? reuse : kmalloc(RMNET_CTL_MRU, gfp);
		reuse = NULL;
		if (!buf)
			return;
		spin_lock_bh(&ctx->rx_lock);
		rc = mhi_queue_buf(ctx->mhi_dev, DMA_FROM_DEVICE, buf,
				   RMNET_CTL_MRU, MHI_EOT);
		spin_unlock_bh(&ctx->rx_lock);
		if (rc) {
			kfree(buf);
			return;
		}
	}
}

static void fx3_rmnet_ctl_dl_cb(struct mhi_device *mhi_dev,
				struct mhi_result *res)
{
	struct fx3_rmnet_ctl *ctx = dev_get_drvdata(&mhi_dev->dev);

	if (!ctx) {
		kfree(res->buf_addr);
		return;
	}
	if (res->transaction_status == -ENOTCONN) {
		kfree(res->buf_addr);
		return;
	}
	if (!res->transaction_status && res->bytes_xferd) {
		atomic64_inc(&ctx->stats.rx_pkts);
		fx3_qmap_cmd_handler(ctx, res->buf_addr, res->bytes_xferd);
	} else {
		atomic64_inc(&ctx->stats.rx_err);
	}
	fx3_rmnet_ctl_refill(ctx, GFP_ATOMIC, res->buf_addr);
}

static void fx3_rmnet_ctl_ul_cb(struct mhi_device *mhi_dev,
				struct mhi_result *res)
{
	kfree(res->buf_addr);
}

static void fx3_rmnet_ctl_status_cb(struct mhi_device *mhi_dev,
				    enum mhi_callback mhi_cb)
{
	struct fx3_rmnet_ctl *ctx = dev_get_drvdata(&mhi_dev->dev);

	if (!ctx || mhi_cb != MHI_CB_FATAL_ERROR)
		return;
	atomic_inc(&ctx->in_reset);
}

static int fx3_rmnet_ctl_stats_show(struct seq_file *seq, void *arg)
{
	struct fx3_rmnet_ctl *ctx = seq->private;
	struct fx3_rmnet_ctl_stats *s = &ctx->stats;

	seq_printf(seq, "rx_pkts=%lld\n", (long long)atomic64_read(&s->rx_pkts));
	seq_printf(seq, "rx_invalid=%lld\n", (long long)atomic64_read(&s->rx_invalid));
	seq_printf(seq, "rx_err=%lld\n", (long long)atomic64_read(&s->rx_err));
	seq_printf(seq, "rx_dfc_ind=%lld\n", (long long)atomic64_read(&s->rx_dfc_ind));
	seq_printf(seq, "rx_dfc_ind_short=%lld\n", (long long)atomic64_read(&s->rx_dfc_ind_short));
	seq_printf(seq, "rx_end_marker=%lld\n", (long long)atomic64_read(&s->rx_end_marker));
	seq_printf(seq, "rx_end_marker_short=%lld\n", (long long)atomic64_read(&s->rx_end_marker_short));
	seq_printf(seq, "rx_dfc_config_ack=%lld\n", (long long)atomic64_read(&s->rx_dfc_config_ack));
	seq_printf(seq, "rx_dfc_config_req=%lld\n", (long long)atomic64_read(&s->rx_dfc_config_req));
	seq_printf(seq, "rx_dfc_query_ack=%lld\n", (long long)atomic64_read(&s->rx_dfc_query_ack));
	seq_printf(seq, "rx_dfc_query_req=%lld\n", (long long)atomic64_read(&s->rx_dfc_query_req));
	seq_printf(seq, "rx_powersave_req=%lld\n", (long long)atomic64_read(&s->rx_powersave_req));
	seq_printf(seq, "rx_ll_req=%lld\n", (long long)atomic64_read(&s->rx_ll_req));
	seq_printf(seq, "rx_unknown_req=%lld\n", (long long)atomic64_read(&s->rx_unknown_req));
	seq_printf(seq, "rx_other=%lld\n", (long long)atomic64_read(&s->rx_other));
	seq_printf(seq, "tx_pkts=%lld\n", (long long)atomic64_read(&s->tx_pkts));
	seq_printf(seq, "tx_ack=%lld\n", (long long)atomic64_read(&s->tx_ack));
	seq_printf(seq, "tx_unsupported=%lld\n", (long long)atomic64_read(&s->tx_unsupported));
	seq_printf(seq, "tx_invalid=%lld\n", (long long)atomic64_read(&s->tx_invalid));
	seq_printf(seq, "tx_err=%lld\n", (long long)atomic64_read(&s->tx_err));
	seq_printf(seq, "tx_inband_ack=%lld\n", (long long)atomic64_read(&s->tx_inband_ack));
	seq_printf(seq, "tx_inband_invalid=%lld\n", (long long)atomic64_read(&s->tx_inband_invalid));
	seq_printf(seq, "tx_inband_err=%lld\n", (long long)atomic64_read(&s->tx_inband_err));
	seq_printf(seq, "tx_ctl_fallback=%lld\n", (long long)atomic64_read(&s->tx_ctl_fallback));
	seq_printf(seq, "rx_ind_txinfo=%lld\n", (long long)atomic64_read(&s->rx_ind_txinfo));
	seq_printf(seq, "rx_ind_tx_down=%lld\n", (long long)atomic64_read(&s->rx_ind_tx_down));
	seq_printf(seq, "rx_ind_grant_bytes=%lld\n", (long long)atomic64_read(&s->rx_ind_grant_bytes));
	seq_printf(seq, "in_reset=%d\n", atomic_read(&ctx->in_reset));
	return 0;
}

static int fx3_rmnet_ctl_stats_open(struct inode *inode, struct file *file)
{
	return single_open(file, fx3_rmnet_ctl_stats_show, inode->i_private);
}

static const struct file_operations fx3_rmnet_ctl_stats_fops = {
	.owner = THIS_MODULE,
	.open = fx3_rmnet_ctl_stats_open,
	.read = seq_read,
	.llseek = seq_lseek,
	.release = single_release,
};

static void fx3_rmnet_ctl_stats_init(struct fx3_rmnet_ctl_stats *s)
{
	atomic64_set(&s->rx_pkts, 0);
	atomic64_set(&s->rx_invalid, 0);
	atomic64_set(&s->rx_err, 0);
	atomic64_set(&s->rx_dfc_ind, 0);
	atomic64_set(&s->rx_dfc_ind_short, 0);
	atomic64_set(&s->rx_end_marker, 0);
	atomic64_set(&s->rx_end_marker_short, 0);
	atomic64_set(&s->rx_dfc_config_ack, 0);
	atomic64_set(&s->rx_dfc_config_req, 0);
	atomic64_set(&s->rx_dfc_query_ack, 0);
	atomic64_set(&s->rx_dfc_query_req, 0);
	atomic64_set(&s->rx_powersave_req, 0);
	atomic64_set(&s->rx_ll_req, 0);
	atomic64_set(&s->rx_unknown_req, 0);
	atomic64_set(&s->rx_other, 0);
	atomic64_set(&s->tx_ack, 0);
	atomic64_set(&s->tx_unsupported, 0);
	atomic64_set(&s->tx_invalid, 0);
	atomic64_set(&s->tx_err, 0);
	atomic64_set(&s->tx_pkts, 0);
	atomic64_set(&s->tx_inband_ack, 0);
	atomic64_set(&s->tx_inband_invalid, 0);
	atomic64_set(&s->tx_inband_err, 0);
	atomic64_set(&s->tx_ctl_fallback, 0);
	atomic64_set(&s->rx_ind_txinfo, 0);
	atomic64_set(&s->rx_ind_tx_down, 0);
	atomic64_set(&s->rx_ind_grant_bytes, 0);
}

static int fx3_rmnet_ctl_probe(struct mhi_device *mhi_dev,
			       const struct mhi_device_id *id)
{
	struct fx3_rmnet_ctl *ctx;
	int rc;

	ctx = devm_kzalloc(&mhi_dev->dev, sizeof(*ctx), GFP_KERNEL);
	if (!ctx)
		return -ENOMEM;
	ctx->mhi_dev = mhi_dev;
	spin_lock_init(&ctx->rx_lock);
	spin_lock_init(&ctx->tx_lock);
	atomic_set(&ctx->in_reset, 0);
	fx3_rmnet_ctl_stats_init(&ctx->stats);
	dev_set_drvdata(&mhi_dev->dev, ctx);

	rc = mhi_prepare_for_transfer(mhi_dev);
	if (rc) {
		dev_err(&mhi_dev->dev, "mhi_prepare_for_transfer failed: %d\n", rc);
		return rc;
	}
	fx3_rmnet_ctl_refill(ctx, GFP_KERNEL, NULL);

	ctx->dbgfs_dir = debugfs_create_dir(FX3_RMNET_CTL_DBGFS, NULL);
	if (!IS_ERR_OR_NULL(ctx->dbgfs_dir) &&
	    !debugfs_create_file("stats", 0444, ctx->dbgfs_dir, ctx,
				 &fx3_rmnet_ctl_stats_fops))
		dev_warn(&mhi_dev->dev, "failed to create debugfs stats\n");

	dev_info(&mhi_dev->dev, "fx3_rmnet_ctl probed\n");
	return 0;
}

static void fx3_rmnet_ctl_remove(struct mhi_device *mhi_dev)
{
	struct fx3_rmnet_ctl *ctx = dev_get_drvdata(&mhi_dev->dev);

	if (ctx && ctx->dbgfs_dir)
		debugfs_remove_recursive(ctx->dbgfs_dir);
	mhi_unprepare_from_transfer(mhi_dev);
	dev_set_drvdata(&mhi_dev->dev, NULL);
	dev_info(&mhi_dev->dev, "fx3_rmnet_ctl removed\n");
}

static const struct mhi_device_id fx3_rmnet_ctl_match[] = {
	{ .chan = "RMNET_CTL" },
	{}
};
MODULE_DEVICE_TABLE(mhi, fx3_rmnet_ctl_match);

static struct mhi_driver fx3_rmnet_ctl_driver = {
	.probe = fx3_rmnet_ctl_probe,
	.remove = fx3_rmnet_ctl_remove,
	.dl_xfer_cb = fx3_rmnet_ctl_dl_cb,
	.ul_xfer_cb = fx3_rmnet_ctl_ul_cb,
	.status_cb = fx3_rmnet_ctl_status_cb,
	.id_table = fx3_rmnet_ctl_match,
	.driver = {
		.name = "fx3_rmnet_ctl",
		.owner = THIS_MODULE,
	},
};
module_mhi_driver(fx3_rmnet_ctl_driver);

MODULE_DESCRIPTION("FX3 upstream-ABI MHI RMNET_CTL transport + QMAP ctl ACK handler");
MODULE_LICENSE("GPL v2");
