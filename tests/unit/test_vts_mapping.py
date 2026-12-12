"""Unit tests for VTube Studio Cubism parameter mapping and custom input registration."""

from __future__ import annotations

import pytest

from core.avatar.vts_client import CUSTOM_VTS_PARAMETERS, VTSClient, map_cubism_to_vts
from core.engine.state_manager import StateManager


def test_map_cubism_to_vts_translates_and_clamps_all_channels() -> None:
    cubism = {
        "ParamMouthOpenY": 1.4,
        "ParamMouthForm": -1.0,
        "ParamAngleX": 45.0,
        "ParamAngleY": -12.5,
        "ParamAngleZ": 8.0,
        "ParamEyeBallX": -0.5,
        "ParamEyeBallY": 0.75,
        "ParamBrowLY": 0.5,
        "ParamBrowRY": 0.5,
        "ParamBodyAngleX": 14.0,
        "ParamBodyAngleY": -3.0,
        "ParamBodyAngleZ": 4.5,
        "ParamEyeLSmile": 0.9,
        "ParamEyeRSmile": 0.9,
        "ParamCheek": 0.35,
        "ParamBreath": 0.6,
        "ParamUnmappedInternal": 1.0,
    }
    mapped = map_cubism_to_vts(cubism)

    assert mapped["MouthOpen"] == pytest.approx(1.0)
    assert mapped["MouthSmile"] == pytest.approx(0.0)
    assert mapped["FaceAngleX"] == pytest.approx(30.0)
    assert mapped["FaceAngleY"] == pytest.approx(-12.5)
    assert mapped["FaceAngleZ"] == pytest.approx(8.0)
    assert mapped["EyeLookX"] == pytest.approx(-0.5)
    assert mapped["EyeLookY"] == pytest.approx(0.75)
    assert mapped["Brows"] == pytest.approx(0.75)
    assert mapped["ViLuluBodyX"] == pytest.approx(10.0)
    assert mapped["ViLuluBodyY"] == pytest.approx(-3.0)
    assert mapped["ViLuluBodyZ"] == pytest.approx(4.5)
    assert mapped["ViLuluEyeSmile"] == pytest.approx(0.9)
    assert mapped["ViLuluCheek"] == pytest.approx(0.35)
    assert mapped["ViLuluBreath"] == pytest.approx(0.6)
    assert "ParamUnmappedInternal" not in mapped


def test_custom_vts_parameters_definitions_are_valid() -> None:
    names = [p["parameterName"] for p in CUSTOM_VTS_PARAMETERS]
    assert names == [
        "ViLuluBodyX",
        "ViLuluBodyY",
        "ViLuluBodyZ",
        "ViLuluEyeSmile",
        "ViLuluCheek",
        "ViLuluBreath",
    ]
    for spec in CUSTOM_VTS_PARAMETERS:
        assert spec["min"] <= spec["defaultValue"] <= spec["max"]


@pytest.mark.asyncio
async def test_vts_client_registers_custom_params_and_injects_mapped_payload() -> None:
    client = VTSClient(StateManager())
    sent_payloads: list[dict] = []

    async def fake_request(message_type: str, data: dict | None = None) -> dict:
        if message_type == "InputParameterListRequest":
            return {
                "messageType": "InputParameterListResponse",
                "data": {"defaultParameters": [{"name": "MouthOpen"}], "customParameters": [{"name": "ViLuluBodyX"}]},
            }
        if message_type == "ParameterCreationRequest":
            sent_payloads.append({"type": message_type, "data": data})
            return {"messageType": "ParameterCreationResponse", "data": {"parameterName": (data or {}).get("parameterName")}}
        return {"messageType": message_type, "data": {}}

    async def fake_send(payload: dict) -> None:
        sent_payloads.append(payload)

    client._request = fake_request  # type: ignore[method-assign]
    client._send = fake_send  # type: ignore[method-assign]
    client._ws = object()
    client._authenticated = True

    await client._register_custom_parameters()
    created_names = [p["data"]["parameterName"] for p in sent_payloads if p.get("type") == "ParameterCreationRequest"]
    assert "ViLuluBodyX" not in created_names
    assert len(created_names) == 5

    sent_payloads.clear()
    ok = await client.send_parameters({"ParamMouthOpenY": 0.7, "ParamBodyAngleX": 3.5})
    assert ok is True
    assert len(sent_payloads) == 1
    inject_req = sent_payloads[0]
    assert inject_req["messageType"] == "InjectParameterDataRequest"
    assert inject_req["data"]["mode"] == "set"
    param_map = {item["id"]: item["value"] for item in inject_req["data"]["parameterValues"]}
    assert param_map == {"MouthOpen": 0.7, "ViLuluBodyX": 3.5}
