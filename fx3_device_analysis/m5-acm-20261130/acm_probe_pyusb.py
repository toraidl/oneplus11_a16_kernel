#!/usr/bin/env python3
"""Raw USB CDC-ACM probe for the Find X3 M5 gadget.

Bypasses the host tty/cdc_acm layer: detaches the kernel driver, claims the
CDC comm/data interfaces, sends SET_CONTROL_LINE_STATE + SET_LINE_CODING, then
writes a bulk OUT packet and reads bulk IN.  The device-side ttyGS0 echo child
should return FX3ACM:<payload>.
"""
import argparse
import json
import time
import usb.core
import usb.util

VID = 0x1d6b
PID = 0x0104


def find_device(wait_s):
    end = time.time() + wait_s
    while time.time() < end:
        dev = usb.core.find(idVendor=VID, idProduct=PID)
        if dev is not None:
            return dev
        time.sleep(1)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=int, default=240)
    ap.add_argument("--read", type=int, default=30)
    ap.add_argument("--json-out", default="/tmp/m5-pyusb.json")
    args = ap.parse_args()
    out = {"schema": "fx3-m5-pyusb/1", "vidpid": "1d6b:0104", "status": "fail",
           "errors": [], "interfaces": [], "sent": "FX3-ACM-PING", "received": ""}
    t0 = time.time()
    dev = find_device(args.wait)
    if dev is None:
        out["reason"] = "not_found"
        out["elapsed_s"] = round(time.time() - t0, 3)
        print(json.dumps(out, ensure_ascii=False))
        open(args.json_out, "w").write(json.dumps(out, ensure_ascii=False) + "\n")
        return 1
    out["found_after_s"] = round(time.time() - t0, 3)
    try:
        try:
            dev.set_configuration()
        except usb.core.USBError as e:
            out["errors"].append("set_configuration: %s" % e)
        cfg = dev.get_active_configuration()
        for intf in cfg:
            out["interfaces"].append({"num": intf.bInterfaceNumber,
                                      "class": intf.bInterfaceClass,
                                      "subclass": intf.bInterfaceSubClass,
                                      "protocol": intf.bInterfaceProtocol})
        comm = None
        data = None
        for intf in cfg:
            if intf.bInterfaceClass == 2 and comm is None:
                comm = intf
            if intf.bInterfaceClass == 10 and data is None:
                data = intf
        if data is None:
            data = next((i for i in cfg if any(
                usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK
                for e in i)), None)
        if comm is None or data is None:
            out["reason"] = "interface_not_found"
            raise RuntimeError("comm/data interface not found")
        for intf in (comm, data):
            try:
                if dev.is_kernel_driver_active(intf.bInterfaceNumber):
                    dev.detach_kernel_driver(intf.bInterfaceNumber)
                    out["errors"].append("detached kernel driver if%d" % intf.bInterfaceNumber)
            except Exception as e:
                out["errors"].append("detach if%d: %s" % (intf.bInterfaceNumber, e))
            usb.util.claim_interface(dev, intf.bInterfaceNumber)
        # DTR + RTS, then 115200 8N1
        try:
            dev.ctrl_transfer(0x21, 0x22, 0x3, comm.bInterfaceNumber, None, timeout=5000)
            dev.ctrl_transfer(0x21, 0x20, 0, comm.bInterfaceNumber,
                              bytes([0x00, 0xC2, 0x01, 0x00, 0x00, 0x00, 0x08]), timeout=5000)
            out["line_state"] = True
        except Exception as e:
            out["errors"].append("line_state: %s" % e)
        ep_out = next((e for e in data
                       if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT),
                      None)
        ep_in = next((e for e in data
                      if usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN),
                     None)
        if ep_out is None or ep_in is None:
            out["reason"] = "endpoint_not_found"
            raise RuntimeError("bulk endpoints not found")
        payload = b"FX3-ACM-PING\n"
        dev.write(ep_out.bEndpointAddress, payload, timeout=5000)
        out["sent_hex"] = payload.hex()
        buf = bytearray()
        end = time.time() + args.read
        while time.time() < end and len(buf) < 4096:
            try:
                chunk = dev.read(ep_in.bEndpointAddress, 64, timeout=2000)
                buf.extend(bytes(chunk))
                if b"FX3ACM:" in bytes(buf):
                    break
            except usb.core.USBTimeoutError:
                continue
            except usb.core.USBError as e:
                out["errors"].append("read: %s" % e)
                break
        out["received"] = bytes(buf).decode("latin1", "replace")
        out["received_hex"] = bytes(buf).hex()
        out["status"] = "pass" if b"FX3ACM:FX3-ACM-PING" in bytes(buf) else "fail"
        out["reason"] = "ok" if out["status"] == "pass" else "echo_mismatch"
    except Exception as e:
        out["errors"].append(str(e))
        out.setdefault("reason", "exception")
    finally:
        try:
            usb.util.dispose_resources(dev)
        except Exception:
            pass
    out["elapsed_s"] = round(time.time() - t0, 3)
    print(json.dumps(out, ensure_ascii=False))
    open(args.json_out, "w").write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0 if out.get("status") == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
