#!/usr/bin/env python3
"""Conservative DTS audit for enabled Linux consumers of selected TLMM GPIOs."""
from __future__ import annotations
import json, re, sys
from pathlib import Path

TARGET = {28, 29, 30, 31, 40, 41, 42, 43}
DTS = Path(sys.argv[1])
lines = DTS.read_text(errors="replace").splitlines()
nodes = {"/": {"path": "/", "parent": None, "props": {}, "children": []}}
stack = ["/"]
prop_re = re.compile(r'^\s*([A-Za-z0-9_.,+?#-]+)\s*=\s*(.*?)\s*;\s*$')
bool_re = re.compile(r'^\s*([A-Za-z0-9_.,+?#-]+)\s*;\s*$')
for lineno, line in enumerate(lines, 1):
    s=line.strip()
    if not s or s.startswith("/dts-v1") or s.startswith("/memreserve") or s.startswith("//"):
        continue
    if s == "};":
        if len(stack) > 1: stack.pop()
        continue
    if s.endswith("{"):
        name=s[:-1].strip()
        parent=stack[-1]
        path=("/" + name) if parent=="/" else (parent.rstrip("/") + "/" + name)
        nodes[path]={"path":path,"parent":parent,"props":{},"children":[]}
        nodes[parent]["children"].append(path)
        stack.append(path)
        continue
    m=prop_re.match(line)
    if m:
        nodes[stack[-1]]["props"][m.group(1)]={"raw":m.group(2),"line":lineno}
        continue
    m=bool_re.match(line)
    if m:
        nodes[stack[-1]]["props"][m.group(1)]={"raw":"","line":lineno}

# Build phandle map and effective enabled state.
phandles={}
for path,node in nodes.items():
    for key in ("phandle","linux,phandle"):
        raw=node["props"].get(key,{}).get("raw","")
        vals=re.findall(r'0x[0-9a-fA-F]+|\b\d+\b',raw)
        if vals: phandles[int(vals[0],0)]=path

def enabled(path):
    cur=path
    while cur:
        raw=nodes[cur]["props"].get("status",{}).get("raw",'"okay"')
        if raw not in ('"okay"','"ok"'): return False
        cur=nodes[cur]["parent"]
    return True

def cells(raw):
    return [int(x,0) for x in re.findall(r'0x[0-9a-fA-F]+|(?<![A-Za-z0-9_])\d+',raw)]

def strings(raw):
    return re.findall(r'"((?:\\.|[^"\\])*)"',raw)

def pin_strings(raw):
    return [part for value in strings(raw) for part in value.split(r"\0")]

def prop_raw(path,key): return nodes[path]["props"].get(key,{}).get("raw","")
def cell_count(path,key):
    v=cells(prop_raw(path,key)); return v[0] if v else None

tlmm_nodes=[]
for path,node in nodes.items():
    comp=prop_raw(path,"compatible")
    if "qcom,kona-pinctrl" in comp or "qcom,tlmm" in comp or path.endswith("/pinctrl@f000000"):
        if "gpio-controller" in node["props"]: tlmm_nodes.append(path)

target_phandles={n:int(cells(prop_raw(n,"phandle"))[0]) for n in tlmm_nodes if cells(prop_raw(n,"phandle"))}
report={"input_dts":str(DTS),"target_gpio_offsets":sorted(TARGET),"tlmm_nodes":[],"tlmm_tree_properties":[],"enabled_consumer_references":[],"disabled_consumer_references":[],"unresolved":[],"external_unparsed_interrupt_properties":[],"active_pinctrl_states":[],"tlmm_gpio_specifiers":[],"tlmm_interrupt_specifiers":[],"gpio_specifier_properties_scanned":0,"tlmm_gpio_specifier_properties_scanned":0,"interrupt_properties_scanned":0}
for p in tlmm_nodes:
    n=nodes[p]
    report["tlmm_nodes"].append({"path":p,"phandle":target_phandles.get(p),"#gpio-cells":cell_count(p,"#gpio-cells"),"#interrupt-cells":cell_count(p,"#interrupt-cells"),"gpio-controller":("gpio-controller" in n["props"]),"ngpios_property":n["props"].get("ngpios"),"gpio-reserved-ranges":n["props"].get("gpio-reserved-ranges"),"qcom,gpios-reserved":n["props"].get("qcom,gpios-reserved"),"legacy_gpios":n["props"].get("gpios")})
    for k in ("ngpios","gpio-reserved-ranges","qcom,gpios-reserved","gpios","reserved-gpios","reserved_gpios"):
        if k in n["props"]: report["tlmm_tree_properties"].append({"node":p,"property":k,"raw":n["props"][k]["raw"],"line":n["props"][k]["line"]})

# GPIO specifiers: recognize every property containing gpio(s), segment cells by provider.
parsed_gpio_properties=set()
for path,node in nodes.items():
    for key,entry in node["props"].items():
        if "gpio" not in key.lower() or key in ("gpio-controller", "#gpio-cells"):
            continue
        if key in ("qcom,gpios-reserved", "tlmm-vm-gpio-list"):
            continue
        raw=entry["raw"]
        if "<" not in raw:
            # Text-based GPIO names/values are not providers in standard DT GPIO binding.
            continue
        vals=cells(raw)
        # A gpio-hog's gpios tuple is relative to its GPIO-controller parent,
        # rather than an external provider phandle.
        parent=node["parent"]
        if key == "gpios" and parent in tlmm_nodes and "gpio-hog" in node["props"]:
            ng=cell_count(parent,"#gpio-cells") or 0
            if ng == 0 or len(vals) % ng:
                report["unresolved"].append({"node":path,"property":key,"line":entry["line"],"reason":"invalid gpio-hog tuple length","cells":vals})
            else:
                for j in range(0,len(vals),ng):
                    offset=vals[j]
                    if offset in TARGET:
                        item={"node":path,"property":key,"line":entry["line"],"provider":parent,"gpio_offset":offset,"specifier_cells":vals[j:j+ng],"consumer_enabled":enabled(path),"kind":"gpio-hog"}
                        report["enabled_consumer_references" if enabled(path) else "disabled_consumer_references"].append(item)
            report["gpio_specifier_properties_scanned"] += 1
            parsed_gpio_properties.add((path,key))
            continue
        i=0; matched=False
        while i < len(vals):
            provider=phandles.get(vals[i])
            ng=cell_count(provider,"#gpio-cells") if provider else None
            if provider in target_phandles or ng is not None:
                matched=True
                if ng is None or i+1+ng>len(vals):
                    if provider in target_phandles:
                        report["unresolved"].append({"node":path,"property":key,"line":entry["line"],"reason":"TLMM phandle with invalid/unknown #gpio-cells","cells":vals})
                    break
                offset=vals[i+1]
                if provider in target_phandles:
                    item={"node":path,"property":key,"line":entry["line"],"provider":provider,"gpio_offset":offset,"specifier_cells":vals[i:i+1+ng],"consumer_enabled":enabled(path)}
                    report["tlmm_gpio_specifiers"].append(item)
                    report["tlmm_gpio_specifier_properties_scanned"] += 1
                    if offset in TARGET:
                        report["enabled_consumer_references" if enabled(path) else "disabled_consumer_references"].append(item)
                i += 1+ng
            else:
                i += 1
        if matched: report["gpio_specifier_properties_scanned"] += 1
        if matched: parsed_gpio_properties.add((path,key))

# GPIO interrupts: evaluate `interrupt-parent` inheritance and extended tuples.
def effective_interrupt_parent(path):
    raw=prop_raw(path,"interrupt-parent")
    if raw:
        v=cells(raw)
        return v[0] if v else None
    cur=nodes[path]["parent"]
    while cur:
        # An interrupt-controller parent supplies its own domain to children.
        if "interrupt-controller" in nodes[cur]["props"]:
            return cells(prop_raw(cur,"phandle"))[0] if cells(prop_raw(cur,"phandle")) else None
        raw=prop_raw(cur,"interrupt-parent")
        if raw:
            v=cells(raw)
            return v[0] if v else None
        cur=nodes[cur]["parent"]
    return None

for path,node in nodes.items():
    default_ip=effective_interrupt_parent(path)
    if "interrupts" in node["props"]:
        entry=node["props"]["interrupts"]; vals=cells(entry["raw"])
        if default_ip in target_phandles.values():
            p=phandles[default_ip]; nc=cell_count(p,"#interrupt-cells")
            report["interrupt_properties_scanned"] += 1
            if nc is None or not vals or len(vals)%nc:
                report["unresolved"].append({"node":path,"property":"interrupts","line":entry["line"],"reason":"invalid/unknown TLMM interrupt tuple length","cells":vals})
            else:
                for j in range(0,len(vals),nc):
                    item={"node":path,"property":"interrupts","line":entry["line"],"provider":p,"gpio_offset":vals[j],"specifier_cells":vals[j:j+nc],"consumer_enabled":enabled(path)}
                    report["tlmm_interrupt_specifiers"].append(item)
                    if vals[j] in TARGET:
                        report["enabled_consumer_references" if enabled(path) else "disabled_consumer_references"].append(item)
    if "interrupts-extended" in node["props"]:
        entry=node["props"]["interrupts-extended"]; vals=cells(entry["raw"]); i=0
        while i<len(vals):
            p=phandles.get(vals[i]); nc=cell_count(p,"#interrupt-cells") if p else None
            if p is not None and nc and i+1+nc<=len(vals):
                report["interrupt_properties_scanned"] += 1
                if p in target_phandles:
                    item={"node":path,"property":"interrupts-extended","line":entry["line"],"provider":p,"gpio_offset":vals[i+1],"specifier_cells":vals[i+1:i+1+nc],"consumer_enabled":enabled(path)}
                    report["tlmm_interrupt_specifiers"].append(item)
                    if vals[i+1] in TARGET:
                        report["enabled_consumer_references" if enabled(path) else "disabled_consumer_references"].append(item)
                i+=1+nc
            else:
                if vals[i] in target_phandles.values():
                    report["unresolved"].append({"node":path,"property":"interrupts-extended","line":entry["line"],"reason":"TLMM phandle with unknown/invalid #interrupt-cells","remaining_cells":vals[i:]})
                else:
                    report["external_unparsed_interrupt_properties"].append({"node":path,"property":"interrupts-extended","line":entry["line"],"reason":"cannot resolve non-TLMM provider phandle or #interrupt-cells; remaining tuple stream is not decoded","first_cell":vals[i] if i<len(vals) else None,"remaining_cells":vals[i:]})
                break

# Pinctrl properties: only follow pinctrl-N states referenced by enabled nodes.
state_ref_re=re.compile(r'^pinctrl-(\d+)$')
for path,node in nodes.items():
    for key,entry in node["props"].items():
        if not state_ref_re.match(key): continue
        vals=cells(entry["raw"])
        for ph in vals:
            state=phandles.get(ph)
            if state is None:
                report["unresolved"].append({"node":path,"property":key,"line":entry["line"],"reason":"pinctrl state phandle not resolved","phandle":ph}); continue
            # state descendants can hold `pins` and numeric Qualcomm pin arrays.
            candidates=[state]+[p for p in nodes if p.startswith(state.rstrip("/") + "/")]
            for gp in candidates:
                for prop in ("pins","qcom,pins","qcom,tlmm-pins","qcom,tlmm-gpio"):
                    if prop not in nodes[gp]["props"]: continue
                    pe=nodes[gp]["props"][prop]; raw=pe["raw"]
                    hits=set()
                    for st in pin_strings(raw):
                        m=re.fullmatch(r"(?:gpio|GPIO)(\d+)",st)
                        if m and int(m.group(1)) in TARGET: hits.add(int(m.group(1)))
                    if prop != "pins": hits |= set(cells(raw)) & TARGET
                    report["active_pinctrl_states"].append({"consumer":path,"consumer_status":"enabled" if enabled(path) else "disabled","state_node":state,"group_node":gp,"property":prop,"line":pe["line"],"raw":raw,"target_gpio_hits":sorted(hits)})
                    for offset in sorted(hits):
                        item={"node":path,"property":key+" -> "+prop,"line":pe["line"],"provider":state,"gpio_offset":offset,"specifier_cells":raw,"consumer_enabled":enabled(path)}
                        report["enabled_consumer_references" if enabled(path) else "disabled_consumer_references"].append(item)

# Inventory every defined TLMM pin group that uses one of the target lines,
# including groups not selected by any enabled device's pinctrl-N state.
target_defined_pin_groups=[]
for path,node in nodes.items():
    parent=nodes[path]["parent"]
    anc=parent
    inside_tlmm=False
    while anc:
        if anc in tlmm_nodes: inside_tlmm=True; break
        anc=nodes[anc]["parent"]
    if not inside_tlmm: continue
    for prop in ("pins","qcom,pins","qcom,tlmm-pins","qcom,tlmm-gpio"):
        if prop not in node["props"]: continue
        raw=node["props"][prop]["raw"]
        hits=set()
        for st in pin_strings(raw):
            m=re.fullmatch(r"(?:gpio|GPIO)(\d+)",st)
            if m and int(m.group(1)) in TARGET: hits.add(int(m.group(1)))
        if prop != "pins": hits |= set(cells(raw)) & TARGET
        if hits:
            target_defined_pin_groups.append({"node":path,"property":prop,"line":node["props"][prop]["line"],"raw":raw,"target_gpio_hits":sorted(hits),"node_enabled":enabled(path)})
report["defined_tlmm_pin_groups_for_targets"]=target_defined_pin_groups

# Any GPIO-named array that contains the TLMM phandle but could not be
# segmented is a hard unresolved result, not a text-match success.
for path,node in nodes.items():
    for key,entry in node["props"].items():
        low=key.lower()
        if "gpio" in low and key not in ("gpio-controller","#gpio-cells","qcom,gpios-reserved","tlmm-vm-gpio-list") and "<" in entry["raw"]:
            if (path,key) not in parsed_gpio_properties and any(x in target_phandles.values() for x in cells(entry["raw"])):
                report["unresolved"].append({"node":path,"property":key,"line":entry["line"],"reason":"TLMM phandle appears in GPIO-named property that was not segmented"})

out=DTS.with_suffix(".gpio-consumer-audit.json")
out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
print(json.dumps({"nodes":len(nodes),"tlmm_nodes":report["tlmm_nodes"],"gpio_specifier_properties_scanned":report["gpio_specifier_properties_scanned"],"interrupt_properties_scanned":report["interrupt_properties_scanned"],"active_pinctrl_state_groups":len(report["active_pinctrl_states"]),"enabled_consumers":report["enabled_consumer_references"],"disabled_consumers":report["disabled_consumer_references"],"unresolved":report["unresolved"],"external_unparsed_interrupt_properties":len(report["external_unparsed_interrupt_properties"]),"output":str(out)},indent=2))
