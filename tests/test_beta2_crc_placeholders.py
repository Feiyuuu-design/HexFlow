"""Regression: the exact virtual IMU test reported by a beta user."""
import json
import pytest
from hexflow.protocol_import import parse_draft

PREFIX="55 AA 00 00 00 00 00 FA 13 88 DC 0C"
FULL=PREFIX+" 8F 6B"
HEADER="帧格式：定长二进制帧，共14字节，帧头55 AA，CRC-16/MODBUS，低字节在前。"
SPECS=[
    ("roll",2,"int16","little",.01,"deg",0),
    ("pitch",4,"int16","little",.01,"deg",0),
    ("temp",6,"int16","big",.1,"°C",25),
    ("humidity",8,"uint16","big",.01,"%RH",50),
    ("battery_mv",10,"uint16","little",1,"mV",3292),
]
def fixture(sample, source_sample, expected=True, evidence=HEADER):
    fields=[]
    for name,offset,typ,endian,scale,unit,_ in SPECS:
        quote=f"{name}: bytes {offset}-{offset+1}, {typ}, {endian}, scale {scale}, unit {unit}."
        fields.append(dict(name=name,byte_offset=offset,data_type=typ,endian=endian,scale=scale,value_offset=0,unit=unit,evidence=quote))
    readings=[dict(field=name,value=value) for name,_,_,_,_,_,value in SPECS]
    source=HEADER+"\n"+"\n".join(f["evidence"] for f in fields)+"\n示例帧："+source_sample
    if expected:
        source+="\n参考读数："+", ".join(f"{r['field']} {r['value']}" for r in readings)
    obj=dict(status="draft",notes="",template=dict(name="Virtual IMU",framing=dict(header="55 AA",frame_length=14,crc16=True,evidence=evidence),fields=fields),
             sample_hex=sample,expected=readings if expected else [])
    return parse_draft(json.dumps(obj,ensure_ascii=False),source)
@pytest.mark.parametrize("sample",[PREFIX,PREFIX+" <CRC_L> <CRC_H>"])
def test_explicit_placeholder_is_unverified_not_blocked(sample):
    draft=fixture(sample,PREFIX+" <CRC_L> <CRC_H>")
    assert not draft.blocked and draft.template.framing.crc16
    assert not draft.sample_hex and not draft.decoded and not draft.matched
    assert draft.reference_count==0 and any("CRC placeholders" in w for w in draft.warnings)
def test_genuine_short_frame_still_blocked():
    assert fixture(PREFIX,PREFIX).blocked
    assert fixture(PREFIX,PREFIX+" <CRC_H> <CRC_L>").blocked
    assert fixture("55 AA 00 00 00 00 00 FA 13 88 DC 0D",PREFIX+" <CRC_L> <CRC_H>").blocked
def test_real_crc_must_be_checked():
    bad=PREFIX+" 8F 6A"
    assert fixture(bad,bad).blocked
    draft=fixture(FULL,FULL)
    assert not draft.blocked and len(draft.matched)==5
    assert dict(draft.decoded)==pytest.approx({r[0]:r[-1] for r in SPECS})
def test_unmatched_quote_and_no_references_are_not_decode_failures():
    draft=fixture(FULL,FULL,expected=False,evidence="AI paraphrased framing")
    assert not draft.blocked and draft.reference_count==0 and len(draft.decoded)==5
    assert any("Source quotation" in w for w in draft.warnings)
    assert any("decoded successfully" in w for w in draft.warnings)
