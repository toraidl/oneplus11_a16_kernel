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

static void send_qmi(int fd, uint32_t node, uint32_t port, uint16_t txn,
                     uint16_t msg_id, const uint8_t *tlvs, uint16_t tlv_len,
                     const char *label) {
    uint8_t pkt[256];
    struct qmi_hdr *h = (struct qmi_hdr *)pkt;
    h->type = 0x00;
    h->txn_id = txn;
    h->msg_id = msg_id;
    h->msg_len = tlv_len;
    if (tlv_len) memcpy(pkt + sizeof(*h), tlvs, tlv_len);

    struct sockaddr_qrtr dst = {
        .sq_family = AF_QIPCRTR,
        .sq_node = node,
        .sq_port = port,
    };
    ssize_t s = sendto(fd, pkt, sizeof(*h) + tlv_len, 0,
                       (struct sockaddr *)&dst, sizeof(dst));
    if (s < 0) {
        printf("[%s] sendto err=%d (%s)\n", label, errno, strerror(errno));
        return;
    }

    uint8_t rx[512];
    struct sockaddr_qrtr src = {0};
    socklen_t sl = sizeof(src);
    ssize_t n = recvfrom(fd, rx, sizeof(rx), 0, (struct sockaddr *)&src, &sl);
    if (n < 0) {
        printf("[%s] RX timeout/err=%d (%s)\n", label, errno, strerror(errno));
        return;
    }
    const struct qmi_hdr *rh = (const struct qmi_hdr *)rx;
    printf("[%s] RX from %u:%u len=%zd type=0x%02x txn=%u msg=0x%04x",
           label, src.sq_node, src.sq_port, n, rh->type, rh->txn_id, rh->msg_id);
    size_t off = sizeof(*rh);
    while (off + 3 <= (size_t)n) {
        uint8_t t = rx[off];
        uint16_t l = (uint16_t)(rx[off + 1] | (rx[off + 2] << 8));
        if (off + 3 + l > (size_t)n) break;
        if (t == 0x02 && l == 4) {
            uint16_t res = (uint16_t)(rx[off + 3] | (rx[off + 4] << 8));
            uint16_t err = (uint16_t)(rx[off + 5] | (rx[off + 6] << 8));
            printf(" | RESULT=%u ERR=0x%04x(%u)", res, err, err);
        } else {
            printf(" | TLV 0x%02x(%u)", t, l);
        }
        off += 3 + l;
    }
    printf("\n");
}

int main(void) {
    int fd = socket(AF_QIPCRTR, SOCK_DGRAM, 0);
    if (fd < 0) { perror("socket"); return 1; }
    struct timeval tv = { .tv_sec = 2, .tv_usec = 0 };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    uint16_t txn = 1;
    /* 1. Try 0x0021 INIT_MODEM_DRIVER first on Node 3 Port 17 with plat=3 (MSM_ANDROID) and plat=6 (LE_MHI) */
    uint32_t plats[] = { 3, 6, 2, 1 };
    for (int i = 0; i < 4; i++) {
        uint8_t tlv[] = { 0x10, 0x04, 0x00, (uint8_t)plats[i], 0, 0, 0 };
        char lbl[64];
        snprintf(lbl, sizeof(lbl), "N3:17 0x0021 plat=%u", plats[i]);
        send_qmi(fd, 3, 17, txn++, 0x0021, tlv, sizeof(tlv), lbl);
    }
    /* 2. Try 0x0020 INDICATION_REGISTER empty TLV on Node 3 Port 17 and Node 2 Port 20 */
    send_qmi(fd, 3, 17, txn++, 0x0020, NULL, 0, "N3:17 0x0020 empty");
    /* 3. Try 0x0020 with TLV 0x10=1 on Node 2 Port 20 (A5/APSS IPA server!) */
    uint8_t ind10[] = { 0x10, 0x01, 0x00, 0x01 };
    send_qmi(fd, 2, 20, txn++, 0x0020, ind10, sizeof(ind10), "N2:20 0x0020 tlv10=1");
    /* 4. Try 0x0021 plat=6 on Node 2 Port 20 */
    uint8_t p6[] = { 0x10, 0x04, 0x00, 6, 0, 0, 0 };
    send_qmi(fd, 2, 20, txn++, 0x0021, p6, sizeof(p6), "N2:20 0x0021 plat=6");

    close(fd);
    return 0;
}
