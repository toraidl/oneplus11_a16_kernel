#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/socket.h>
#include <sys/time.h>

#define AF_QIPCRTR 42

struct sockaddr_qrtr {
    uint16_t sq_family;
    uint32_t sq_node;
    uint32_t sq_port;
};

struct __attribute__((packed)) qmi_hdr {
    uint8_t  type;
    uint16_t txn_id;
    uint16_t msg_id;
    uint16_t msg_len;
};

static void hexdump(const char *tag, const uint8_t *buf, ssize_t len) {
    printf("%s (%zd bytes):", tag, len);
    for (ssize_t i = 0; i < len; i++) {
        if (i % 16 == 0) printf("\n  %04zx: ", (size_t)i);
        printf("%02x ", buf[i]);
    }
    printf("\n");
}

static void decode_result_tlv(const uint8_t *buf, ssize_t len) {
    if (len < (ssize_t)sizeof(struct qmi_hdr)) return;
    const struct qmi_hdr *h = (const struct qmi_hdr *)buf;
    printf("  QMI hdr: type=0x%02x txn=%u msg_id=0x%04x msg_len=%u\n",
           h->type, h->txn_id, h->msg_id, h->msg_len);
    size_t off = sizeof(*h);
    while (off + 3 <= (size_t)len) {
        uint8_t t = buf[off];
        uint16_t l = (uint16_t)(buf[off + 1] | (buf[off + 2] << 8));
        if (off + 3 + l > (size_t)len) break;
        if (t == 0x02 && l == 4) {
            uint16_t res = (uint16_t)(buf[off + 3] | (buf[off + 4] << 8));
            uint16_t err = (uint16_t)(buf[off + 5] | (buf[off + 6] << 8));
            printf("  TLV 0x02 (QMI_RESULT): result=%u error=0x%04x (%u)\n", res, err, err);
        } else {
            printf("  TLV 0x%02x len=%u\n", t, l);
        }
        off += 3 + l;
    }
}

static int send_qmi(int fd, uint32_t node, uint32_t port, uint16_t txn,
                    uint16_t msg_id, const uint8_t *tlvs, uint16_t tlv_len) {
    uint8_t pkt[256];
    struct qmi_hdr *h = (struct qmi_hdr *)pkt;
    h->type = 0x00; /* QMI_REQUEST */
    h->txn_id = txn;
    h->msg_id = msg_id;
    h->msg_len = tlv_len;
    if (tlv_len) memcpy(pkt + sizeof(*h), tlvs, tlv_len);

    struct sockaddr_qrtr dst = {
        .sq_family = AF_QIPCRTR,
        .sq_node = node,
        .sq_port = port,
    };
    hexdump("TX", pkt, (ssize_t)(sizeof(*h) + tlv_len));
    ssize_t s = sendto(fd, pkt, sizeof(*h) + tlv_len, 0,
                       (struct sockaddr *)&dst, sizeof(dst));
    if (s < 0) {
        perror("sendto");
        return -1;
    }

    uint8_t rx[1024];
    struct sockaddr_qrtr src = {0};
    socklen_t sl = sizeof(src);
    ssize_t n = recvfrom(fd, rx, sizeof(rx), 0, (struct sockaddr *)&src, &sl);
    if (n < 0) {
        printf("RX timeout/error: errno=%d (%s)\n", errno, strerror(errno));
        return -1;
    }
    printf("RX from node=%u port=%u\n", src.sq_node, src.sq_port);
    hexdump("RX", rx, n);
    decode_result_tlv(rx, n);
    return 0;
}

int main(int argc, char **argv) {
    uint32_t node = (argc > 1) ? (uint32_t)strtoul(argv[1], NULL, 0) : 3;
    uint32_t port = (argc > 2) ? (uint32_t)strtoul(argv[2], NULL, 0) : 17;
    uint32_t plat = (argc > 3) ? (uint32_t)strtoul(argv[3], NULL, 0) : 6; /* LE_MHI */

    int fd = socket(AF_QIPCRTR, SOCK_DGRAM, 0);
    if (fd < 0) { perror("socket(AF_QIPCRTR)"); return 1; }
    struct timeval tv = { .tv_sec = 3, .tv_usec = 0 };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    printf("=== QMI_IPA probe -> node=%u port=%u platform_type=%u ===\n", node, port, plat);

    /* 1. QMI_IPA_INDICATION_REGISTER_REQ_V01 (0x0020): TLV 0x10 = master_driver_init_complete=1 */
    uint8_t ind_tlv[] = { 0x10, 0x01, 0x00, 0x01 };
    printf("--- Step 1: QMI_IPA_INDICATION_REGISTER_REQ_V01 (0x0020) ---\n");
    send_qmi(fd, node, port, 1, 0x0020, ind_tlv, sizeof(ind_tlv));

    /* 2. QMI_IPA_INIT_MODEM_DRIVER_REQ_V01 (0x0021): TLV 0x10 = platform_type (u32) */
    uint8_t init_tlv[] = {
        0x10, 0x04, 0x00,
        (uint8_t)(plat & 0xff), (uint8_t)((plat >> 8) & 0xff),
        (uint8_t)((plat >> 16) & 0xff), (uint8_t)((plat >> 24) & 0xff),
    };
    printf("--- Step 2: QMI_IPA_INIT_MODEM_DRIVER_REQ_V01 (0x0021) ---\n");
    send_qmi(fd, node, port, 2, 0x0021, init_tlv, sizeof(init_tlv));

    close(fd);
    return 0;
}
