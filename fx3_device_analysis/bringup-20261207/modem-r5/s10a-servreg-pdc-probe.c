#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <linux/qrtr.h>

struct __attribute__((packed)) qmi_hdr {
    uint8_t  type;
    uint16_t txn;
    uint16_t msg;
    uint16_t len;
};

static int put_tlv(uint8_t *buf, uint8_t type, const void *val, uint16_t len) {
    buf[0] = type;
    buf[1] = len & 0xff;
    buf[2] = (len >> 8) & 0xff;
    if (len) memcpy(buf + 3, val, len);
    return 3 + len;
}

static const char *state_str(int32_t s) {
    switch ((uint32_t)s) {
    case 0x0fffffffU: return "UP(0x0fffffff)";
    case 0x1fffffffU: return "DOWN(0x1fffffff)";
    case 0x7fffffffU: return "UNINIT(0x7fffffff)";
    default: return "OTHER";
    }
}

static int qmi_rpc(int fd, uint32_t node, uint32_t port, uint16_t txn,
                   uint16_t msg, const uint8_t *tlvs, uint16_t tlv_len,
                   uint8_t *rx, size_t rx_sz, int *rx_len_out) {
    uint8_t tx[512];
    struct qmi_hdr *h = (struct qmi_hdr *)tx;
    h->type = 0x00;
    h->txn = txn;
    h->msg = msg;
    h->len = tlv_len;
    if (tlv_len) memcpy(tx + sizeof(*h), tlvs, tlv_len);

    struct sockaddr_qrtr dst = { .sq_family = AF_QIPCRTR, .sq_node = node, .sq_port = port };
    if (sendto(fd, tx, sizeof(*h) + tlv_len, 0, (struct sockaddr *)&dst, sizeof(dst)) < 0)
        return -errno;

    struct sockaddr_qrtr src;
    socklen_t sl = sizeof(src);
    ssize_t n = recvfrom(fd, rx, rx_sz, 0, (struct sockaddr *)&src, &sl);
    if (n < 0) return -errno;
    *rx_len_out = (int)n;
    return 0;
}

static void parse_result(const uint8_t *rx, int n, uint16_t *res_out, uint16_t *err_out) {
    *res_out = 0xffff; *err_out = 0xffff;
    int off = sizeof(struct qmi_hdr);
    while (off + 3 <= n) {
        uint8_t t = rx[off];
        uint16_t l = rx[off+1] | (rx[off+2] << 8);
        if (off + 3 + l > n) break;
        if (t == 0x02 && l == 4) {
            *res_out = rx[off+3] | (rx[off+4] << 8);
            *err_out = rx[off+5] | (rx[off+6] << 8);
        }
        off += 3 + l;
    }
}

static void query_servreg_loc(int fd, uint32_t node, uint32_t port, uint16_t *txn, const char *svc,
                              char domains[][96], uint32_t insts[], int *ndom, int max_dom) {
    uint8_t tlvs[128];
    int p = put_tlv(tlvs, 0x01, svc, (uint16_t)strlen(svc));
    uint8_t rx[4096];
    int n = 0;
    int rc = qmi_rpc(fd, node, port, (*txn)++, 0x0021, tlvs, (uint16_t)p, rx, sizeof(rx), &n);
    if (rc < 0) {
        printf("[SERVREG_LOC %u:%u svc='%s'] err=%d\n", node, port, svc, rc);
        return;
    }
    uint16_t res, err;
    parse_result(rx, n, &res, &err);
    printf("[SERVREG_LOC %u:%u svc='%s'] len=%d RESULT=%u ERR=0x%04x\n", node, port, svc, n, res, err);
    int off = sizeof(struct qmi_hdr);
    while (off + 3 <= n) {
        uint8_t t = rx[off];
        uint16_t l = rx[off+1] | (rx[off+2] << 8);
        if (off + 3 + l > n) break;
        const uint8_t *v = rx + off + 3;
        if (t == 0x10 && l == 2) {
            printf("  total_domains=%u\n", v[0] | (v[1] << 8));
        } else if (t == 0x12 && l >= 1) {
            uint8_t cnt = v[0];
            int q = 1;
            for (int i = 0; i < cnt && q < l; i++) {
                uint8_t slen = v[q++];
                if (q + slen + 9 > l) break;
                char name[96];
                int cp = slen < 95 ? slen : 95;
                memcpy(name, v + q, cp);
                name[cp] = 0;
                q += slen;
                uint32_t inst = v[q] | (v[q+1]<<8) | (v[q+2]<<16) | (v[q+3]<<24);
                uint8_t sdv = v[q+4];
                uint32_t sd = v[q+5] | (v[q+6]<<8) | (v[q+7]<<16) | (v[q+8]<<24);
                q += 9;
                printf("  domain[%d]: name='%s' inst=%u sdv=%u sd=0x%x\n", i, name, inst, sdv, sd);
                if (*ndom < max_dom) {
                    strncpy(domains[*ndom], name, 95);
                    domains[*ndom][95] = 0;
                    insts[*ndom] = inst;
                    (*ndom)++;
                }
            }
        }
        off += 3 + l;
    }
}

static void query_servreg_state(int fd, uint32_t node, uint32_t port, uint16_t *txn, const char *path) {
    uint8_t tlvs[128];
    uint8_t en = 1;
    int p = 0;
    p += put_tlv(tlvs + p, 0x01, &en, 1);
    p += put_tlv(tlvs + p, 0x02, path, (uint16_t)strlen(path));
    uint8_t rx[512];
    int n = 0;
    int rc = qmi_rpc(fd, node, port, (*txn)++, 0x0020, tlvs, (uint16_t)p, rx, sizeof(rx), &n);
    if (rc < 0) {
        printf("  [SERVREG_NOTIF %u:%u path='%s'] err=%d\n", node, port, path, rc);
        return;
    }
    uint16_t res, err;
    parse_result(rx, n, &res, &err);
    int32_t curr = -1; int has_state = 0;
    int off = sizeof(struct qmi_hdr);
    while (off + 3 <= n) {
        uint8_t t = rx[off];
        uint16_t l = rx[off+1] | (rx[off+2] << 8);
        if (off + 3 + l > n) break;
        if (t == 0x10 && l == 4) {
            curr = (int32_t)(rx[off+3] | (rx[off+4]<<8) | (rx[off+5]<<16) | (rx[off+6]<<24));
            has_state = 1;
        }
        off += 3 + l;
    }
    printf("  [SERVREG_NOTIF %u:%u path='%s'] RESULT=%u ERR=0x%04x state=%s (0x%08x)\n",
           node, port, path, res, err, has_state ? state_str(curr) : "NONE", (uint32_t)curr);
    /* Unregister cleanly */
    en = 0; p = 0;
    p += put_tlv(tlvs + p, 0x01, &en, 1);
    p += put_tlv(tlvs + p, 0x02, path, (uint16_t)strlen(path));
    qmi_rpc(fd, node, port, (*txn)++, 0x0020, tlvs, (uint16_t)p, rx, sizeof(rx), &n);
}

static void query_pdc_list(int fd, uint32_t node, uint32_t port, uint16_t *txn, uint32_t cfg_type, const char *label) {
    uint8_t tlvs[64];
    uint32_t tok = 0x1234, cnt = 16;
    int p = 0;
    p += put_tlv(tlvs + p, 0x10, &tok, 4);
    p += put_tlv(tlvs + p, 0x11, &cnt, 4);
    p += put_tlv(tlvs + p, 0x12, &cfg_type, 4);
    uint8_t rx[2048];
    int n = 0;
    int rc = qmi_rpc(fd, node, port, (*txn)++, 0x0022, tlvs, (uint16_t)p, rx, sizeof(rx), &n);
    if (rc < 0) {
        printf("[PDC %u:%u LIST_CONFIGS %s] err=%d\n", node, port, label, rc);
        return;
    }
    uint16_t res, err;
    parse_result(rx, n, &res, &err);
    printf("[PDC %u:%u LIST_CONFIGS %s] resp len=%d RESULT=%u ERR=0x%04x\n", node, port, label, n, res, err);
    /* Read optional indication */
    struct sockaddr_qrtr src;
    socklen_t sl = sizeof(src);
    ssize_t in = recvfrom(fd, rx, sizeof(rx), 0, (struct sockaddr *)&src, &sl);
    if (in > (ssize_t)sizeof(struct qmi_hdr)) {
        struct qmi_hdr *ih = (struct qmi_hdr *)rx;
        printf("  [PDC IND] from %u:%u type=0x%02x msg=0x%04x len=%zd\n",
               src.sq_node, src.sq_port, ih->type, ih->msg, in);
        int off = sizeof(struct qmi_hdr);
        while (off + 3 <= in) {
            uint8_t t = rx[off];
            uint16_t l = rx[off+1] | (rx[off+2] << 8);
            if (off + 3 + l > in) break;
            printf("    TLV 0x%02x len=%u:", t, l);
            for (int k = 0; k < l && k < 24; k++) printf(" %02x", rx[off+3+k]);
            printf("\n");
            off += 3 + l;
        }
    } else {
        printf("  [PDC IND] none/timeout (errno=%d)\n", errno);
    }
}

int main(void) {
    int fd = socket(AF_QIPCRTR, SOCK_DGRAM, 0);
    if (fd < 0) { perror("socket"); return 1; }
    struct timeval tv = { .tv_sec = 2, .tv_usec = 0 };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    uint16_t txn = 1;
    char domains[32][96];
    uint32_t insts[32];
    int ndom = 0;

    printf("=== 1. SERVREG_LOC (Node 1 Port 16404) GET_DOMAIN_LIST ===\n");
    query_servreg_loc(fd, 1, 16404, &txn, "tms/servreg", domains, insts, &ndom, 32);
    query_servreg_loc(fd, 1, 16404, &txn, "modem/modem_rfs", domains, insts, &ndom, 32);
    query_servreg_loc(fd, 1, 16404, &txn, "kernel/elf_loader", domains, insts, &ndom, 32);

    printf("\n=== 2. SERVREG_NOTIF (Node 3 Port 2, inst=165) QUERY PD STATES ===\n");
    for (int i = 0; i < ndom; i++) {
        if (insts[i] == 165 || strstr(domains[i], "mdm") || strstr(domains[i], "modem")) {
            query_servreg_state(fd, 3, 2, &txn, domains[i]);
        }
    }
    /* Also probe standard SDX55M MPSS paths directly */
    const char *extra[] = {
        "mdm/modem/root_pd",
        "msm/modem/root_pd",
        "mdm/modem/wlan_pd",
        "mdm/modem/audio_pd",
        "mdm/modem/oem_pd",
        NULL
    };
    for (int i = 0; extra[i]; i++) {
        query_servreg_state(fd, 3, 2, &txn, extra[i]);
    }

    printf("\n=== 3. PDC (Node 3 Port 16) LIST_CONFIGS (read-only) ===\n");
    query_pdc_list(fd, 3, 16, &txn, 1, "SW");
    query_pdc_list(fd, 3, 16, &txn, 0, "HW");

    close(fd);
    return 0;
}
