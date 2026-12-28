# Description: Load and shape tests for the maps added from public device previews and secondary sources.
# File: test_preview_maps.py
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Each protocol must load, keep unique variable names per register type, stay read only and name its sources.
The anchor in each case is one polled row of the map; these maps are not hardware tested.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import NamedTuple

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols"
TYPES: dict[str, Registry_Type] = {
    "holding": Registry_Type.HOLDING,
    "input": Registry_Type.INPUT,
    "coil": Registry_Type.COIL,
    "discrete": Registry_Type.DISCRETE,
}


class Case(NamedTuple):
    name: str
    folder: str
    registry: str
    register: str
    variable: str


CASES: list[Case] = [
    Case("acrel_acr10r", "acrel", "holding", "3", "secondary_side_rated_voltage_ue_v"),
    Case("acrel_adl100", "acrel", "holding", "12", "voltage"),
    Case("acrel_adl300", "acrel", "holding", "0", "current_total_kwh"),
    Case("acrel_pz300", "acrel", "holding", "0", "1_voltage_effective_value_v"),
    Case("acrel_pz72_e3_p80_e3_pz96_e3", "acrel", "holding", "37", "phase_voltage_a_v"),
    Case("acrel_pz80", "acrel", "holding", "0", "voltage_effective_value_v"),
    Case("allen_bradley_powermonitor_3000", "allen_bradley", "input", "108", "l1_n_voltage_v"),
    Case("baker_hughes_suresens_sda", "baker_hughes", "input", "21", "gauge_1_status_gauge_status_0_good"),
    Case("bytronic_by4100", "bytronic", "holding", "570", "energia_attiva_consumata_kwh"),
    Case("bytronic_by6150", "bytronic", "holding", "526", "voltage_v1_volt"),
    Case("bytronic_by8700", "bytronic", "holding", "593", "ampere_ora_positivi_ah"),
    Case("cewe_cdm", "cewe", "holding", "4096", "v1_l_n_voltage_phase_1_v"),
    Case("cewe_prometer", "cewe", "holding", "0", "phase_voltage_l1_1_volts"),
    Case("cewe_prometer_100", "cewe", "input", "1012", "meter_primary_voltage_volt"),
    Case("chint_cps", "chint", "input", "31", "grid_voltage_uab_v"),
    Case("chint_ddsu666_h", "chint", "input", "2016", "pvn_voltage_v"),
    Case("chint_dtsu666", "chint", "holding", "0", "revision"),
    Case("continental_control_systems_wattnode", "continental_control_systems", "holding", "1017", "average_phase_to_neutral_voltage_v"),
    Case("delab_pqm", "delab", "holding", "8", "voltage_l1_v"),
    Case("delta_dpm_520", "delta", "holding", "256", "voltage_a_n_v"),
    Case("delta_dpm_530", "delta", "holding", "256", "voltage_a_n_v"),
    Case("dent_powerscout_3037", "dent", "holding", "4016", "voltage_line_to_line_volts"),
    Case("dent_powerscout_3_8_viewpoint", "dent", "holding", "4016", "volts_line_to_line_avg_volts"),
    Case("eaton_93pm", "eaton", "holding", "1358", "nominal_input_voltage_l_l_idevicevoltsinrating"),
    Case("eaton_bladeups", "eaton", "input", "1358", "nominal_input_voltage_idevicevoltsinratingvalue"),
    Case("eaton_em19_m", "eaton", "holding", "515", "forwardenergy"),
    Case("eaton_em20", "eaton", "holding", "66", "totalenergy"),
    Case("eaton_em22_din", "eaton", "holding", "34", "totalenergy"),
    Case("eaton_iq100", "eaton", "holding", "1011", "amps_a_amps"),
    Case("eaton_iq250_iq260", "eaton", "holding", "6005", "phase_a_voltage_harmonic_magnitudes_0_01"),
    Case("eaton_iq_dp_4000", "eaton", "input", "6006", "real_power_w"),
    Case("eaton_power_xpert_meter_pxm_1000", "eaton", "input", "12291", "phase_voltage_v1"),
    Case("eaton_pxm1000_series", "eaton", "input", "12291", "phase_voltage_v1"),
    Case("eaton_pxm2000", "eaton", "input", "1356", "nominal_voltage_idevicevoltsratingvalue"),
    Case("eaton_pxm3000", "eaton", "holding", "1590", "percentvoltageunbalance"),
    Case("eaton_pxm4000", "eaton", "holding", "14112", "demandampsavg"),
    Case("edme_genius_mk6", "edme", "input", "9001", "phase_a_voltage"),
    Case("edmi_atlas_mk10", "edmi", "holding", "60", "power_factor"),
    Case("edmi_atlas_mk7", "edmi", "holding", "60", "power_factor"),
    Case("electrex_est", "electrex", "input", "0", "voltage"),
    Case("electrex_exa", "electrex", "holding", "200", "phase_to_neutral_voltage_thd"),
    Case("electrex_flash_96", "electrex", "holding", "200", "phase_to_neutral_voltage_thd"),
    Case("electrex_plus", "electrex", "input", "0", "voltage"),
    Case("electro_industries_shark_200", "electro_industries", "holding", "1062", "voltage_unbalance_zero_sequence_component_component"),
    Case("electro_industries_shark_200_200t", "electro_industries", "holding", "6045", "phase_a_voltage_harmonic_phases_0_1_degree"),
    Case("electro_industries_shark_50", "electro_industries", "holding", "1011", "amps_a"),
    Case("electropribor_shch_02_72_96_120", "electropribor", "input", "9", "frequency_1"),
    Case("elmeasure_basic", "elmeasure", "holding", "148", "current_average"),
    Case("elmeasure_energy_process_monitor", "elmeasure", "holding", "148", "current_total"),
    Case("elmeasure_little_genius_plus", "elmeasure", "holding", "148", "current_average"),
    Case("elmeasure_mps8000_mpu5110", "elmeasure", "holding", "184", "voltage_r_harmonics"),
    Case("elmeasure_prepaid_1p_prepaid_3p", "elmeasure", "holding", "148", "current_total"),
    Case("elster_a110c_a1100", "elster", "input", "0", "meter1_import_rate1"),
    Case("elster_a1140_a1700", "elster", "input", "52", "kwhtotalexport"),
    Case("enerdis_enerium_100_200", "enerdis", "holding", "1348", "unbalance_of_the_voltages"),
    Case("enerdis_enerium_30", "enerdis", "holding", "2562", "voltage_present_hour_meter"),
    Case("enerdis_enerium_50_150", "enerdis", "holding", "1348", "unbalance_of_the_voltages"),
    Case("enerdis_enerium_power_monitor_100_200_300", "enerdis", "holding", "1348", "voltage_unbalance"),
    Case("entes_emm", "entes", "holding", "0", "voltage_l1_n_v"),
    Case("entes_epm_07", "entes", "holding", "164", "l1_phase_max_voltage_volt"),
    Case("entes_epr04", "entes", "holding", "32768", "voltage_transformer_ratio"),
    Case("entes_es32", "entes", "holding", "5", "voltage_v"),
    Case("entes_mpr1_series", "entes", "holding", "0", "voltage_l1_n_v10"),
    Case("entes_mpr60", "entes", "holding", "16384", "voltage_ln1_v"),
    Case("entes_mpr7", "entes", "holding", "0", "l1_phase_voltage_vot"),
    Case("epever_b_series", "epever", "input", "12288", "array_rated_voltage_v"),
    Case("epsolar_ls_b", "epsolar", "input", "12288", "charging_equipment_rated_input_voltage"),
    Case("ff_le_03mq", "ff", "input", "0", "voltage_l1_n"),
    Case("finder_7e", "finder", "holding", "4096", "ph_1_n_voltage_v"),
    Case("forlong_drs_202m", "forlong", "input", "16", "voltage_l1_v"),
    Case("forlong_drt_301c_ii", "forlong", "input", "16", "voltage_l1_v"),
    Case("forlong_drt_301m", "forlong", "holding", "16", "voltage_l1_v"),
    Case("frako_ema1496", "frako", "input", "0", "voltage_l1_n"),
    Case("ge_epm_7000_epm_7100", "ge", "holding", "6005", "phase_a_voltage_harmonic_magnitudes"),
    Case("herholdt_ecs", "herholdt", "holding", "4267", "l1_n_voltage_v"),
    Case("herholdt_ecsem", "herholdt", "holding", "4267", "l1_n_voltage_v"),
    Case("herholdt_m1pro_m3pro", "herholdt", "holding", "4267", "phase_voltage_l1_n_v"),
    Case("hiking_dds238_1_zn", "hiking", "holding", "12", "voltage_v"),
    Case("hobut_m550_m560", "hobut", "input", "50", "neutralcurrent"),
    Case("hobut_m553", "hobut", "input", "50", "neutralcurrent"),
    Case("hobut_m850_dc", "hobut", "input", "18", "kw_sum"),
    Case("hobut_m850_lthn", "hobut", "input", "50", "neutralcurrent"),
    Case("hobut_m880", "hobut", "input", "50", "neutralcurrent"),
    Case("honeywell_eem230", "honeywell", "holding", "34", "urms_effective_voltage"),
    Case("huawei_smartlogger", "huawei", "holding", "32260", "grid_a_phase_voltage"),
    Case("i_real_ws0101", "i_real", "input", "132", "current_active_tariff"),
    Case("integra_ci1", "integra", "holding", "3", "hiegyexppow_kwh"),
    Case("integra_ci3_ri3", "integra", "holding", "6", "kp1_kw"),
    Case("iskra_ecs3", "iskra", "holding", "4267", "l1_n_voltage_v"),
    Case("iskra_mt880", "iskra", "holding", "296", "instantaneous_voltage_l1"),
    Case("janitza_b2x", "janitza", "holding", "4543", "rd_wr_s0_power_avg_0"),
    Case("kamstrup_multical", "kamstrup", "holding", "12", "actual_power"),
    Case("kamstrup_multical_comm_module", "kamstrup", "holding", "12", "actual_power"),
    Case("kraft_flexkraft_dual", "kraft", "input", "3", "output_voltage_v"),
    Case("kraft_flexkraft_single", "kraft", "input", "16", "long_status_sensor"),
    Case("larsen_toubro_er300p", "larsen_toubro", "input", "0", "r_line_voltage_v"),
    Case("larsen_toubro_quasar", "larsen_toubro", "input", "0", "phase_1_voltage"),
    Case("larsen_toubro_vega", "larsen_toubro", "input", "0", "r_phase_voltage"),
    Case("lifasa_master_control_var", "lifasa", "input", "0", "l1_phase_voltage_v"),
    Case("lifasa_mca_plus_ii", "lifasa", "input", "0", "l1_phase_voltage_v"),
    Case("lovato_rgk800", "lovato", "holding", "2", "l1_phase_voltage_mains_v"),
    Case("masibus_pm2160_3p3w", "masibus", "input", "0", "frequency"),
    Case("masibus_pm2160_3p4w", "masibus", "input", "0", "frequency"),
    Case("meatrol_me237", "meatrol", "holding", "1000", "voltage_value_of_phase_a_v"),
    Case("meatrol_me437", "meatrol", "holding", "2083", "phase_1_x_times_harmonics_voltage_distortion"),
    Case("metering_dynamics_smarthub", "metering_dynamics", "holding", "58", "frequency"),
    Case("mikro_dpm380", "mikro", "holding", "4028", "voltage_phase_l12_v"),
    Case("mikro_dpm680", "mikro", "holding", "4028", "voltage_line_ab_v"),
    Case("mikro_pfrlcd", "mikro", "holding", "19", "phase_voltage_a_vrms"),
    Case("national_meter_series_3000_4000", "national_meter", "holding", "2", "current_phase_1_ma"),
    Case("noname_ddm18sd", "noname", "input", "0", "voltage"),
    Case("northern_design_cube_350_400", "northern_design", "holding", "2822", "phase_1_amps_cube_350_only_amps"),
    Case("northern_design_multicube_modbus", "northern_design", "holding", "2822", "phase_1_amps_amps"),
    Case("northern_design_pm390", "northern_design", "holding", "5388", "phase_1_amps_amps"),
    Case("nzif_set_4tm", "nzif", "holding", "4361", "device_1_voltage_a"),
    Case("obvius_a90dc_12", "obvius", "holding", "10", "channel_1_current_instantaneous_a"),
    Case("odenberg_halo_sorter", "odenberg", "holding", "2", "current_program_id"),
    Case("ohio_semitronics_wvx_wtx_wmx", "ohio_semitronics", "input", "5220", "current_l1"),
    Case("omega_cn7000", "omega", "holding", "4127", "alarm_1_type"),
    Case("orno_or_we_514_515", "orno", "holding", "305", "phase_voltage_v1_v"),
    Case("outback_mate3s", "outback", "holding", "40525", "phase_voltage_ab_v"),
    Case("owen_brothers_ob115", "owen_brothers", "holding", "2", "voltage"),
    Case("owen_brothers_ob418", "owen_brothers", "holding", "16", "voltage"),
    Case("owen_brothers_ob737", "owen_brothers", "holding", "4096", "conductor_voltage_to_n_u1_v"),
    Case("phoenix_contact_eem_em3xx", "phoenix_contact", "holding", "50514", "u12_conductor_voltage_1_2"),
    Case("phoenix_contact_eem_ma", "phoenix_contact", "holding", "50514", "u12_conductor_voltage_v"),
    Case("power_one_pvi_aurora", "power_one", "holding", "148", "3_phases_grid_voltage_module_01_slave_volt_rms"),
    Case("saci_ahm1", "saci", "input", "518", "positive_sequence_component_of_voltage_v"),
    Case("saci_ang96", "saci", "input", "0", "voltage_v"),
    Case("saci_m2dl2", "saci", "input", "12", "voltage_v"),
    Case("saci_tcil2", "saci", "input", "96", "average_value_of_three_phase_voltages_v"),
    Case("saia_ald1_ale3_awd3", "saia", "holding", "1", "supported_register_count"),
    Case("satec_powermeters", "satec", "holding", "256", "voltage_l1l12_v"),
    Case("schneider_cm2000", "schneider", "holding", "1014", "voltage_phase_a_to_b_volts"),
    Case("schneider_em4800", "schneider", "holding", "900", "meter_1_pf"),
    Case("schneider_em6400", "schneider", "holding", "2307", "max_voltage_l_l_avg"),
    Case("schneider_em7290", "schneider", "holding", "2309", "max_voltage_l_l_avg"),
    Case("schneider_iem3000", "schneider", "holding", "29", "meter_name"),
    Case("schneider_ion7400", "schneider", "holding", "3021", "voltage_a_b_v"),
    Case("schneider_ion7500_ion7550", "schneider", "holding", "10", "vln_a_voltsampsfreq_1"),
    Case("schneider_ion8800", "schneider", "holding", "10", "uln_1_voltsampsfreq"),
    Case("schneider_pm200", "schneider", "holding", "4106", "scale_factor_v_voltage"),
    Case("schneider_pm210", "schneider", "holding", "7032", "command_status"),
    Case("schneider_pm5000_pm5100_pm5300", "schneider", "holding", "29", "meter_name"),
    Case("schneider_pm5500_pm5560_pm5580", "schneider", "holding", "29", "meter_name"),
    Case("schneider_pm5650_pm5760", "schneider", "holding", "29", "meter_name"),
    Case("schneider_pm8000", "schneider", "holding", "3020", "voltage_a_b_v"),
    Case("schneider_symmetra_px", "schneider", "holding", "4359", "battery_voltage"),
    Case("schrack_na96", "schrack", "holding", "769", "phase_1_phase_voltage_mv"),
    Case("sel_351a", "sel", "input", "30", "forwardenergy"),
    Case("sel_710", "sel", "input", "685", "percentvoltageunbalance"),
    Case("sel_735", "sel", "holding", "358", "va_rms_voltage_va"),
    Case("sel_751a", "sel", "input", "685", "percentvoltageunbalance"),
    Case("selec_em2m_1p", "selec", "input", "20", "voltage_l_n"),
    Case("selec_mfm383a", "selec", "input", "0", "voltage_v1n"),
    Case("siemens_sem3_series", "siemens", "holding", "11906", "monitor_1_current_phase_1_amps"),
    Case("siemens_sicam_p", "siemens", "holding", "258", "pf_l1"),
    Case("sigineer_grid_inverter", "sigineer", "input", "6", "battery_voltage_v"),
    Case("sinotimer_dds578", "sinotimer", "holding", "0", "voltage_a_v"),
    Case("smartprocess_smartrail_x835", "smartprocess", "holding", "8", "system_current_00"),
    Case("socomec_countis_e63", "socomec", "holding", "50514", "phase_to_phase_voltage_u12"),
    Case("socomec_countis_eci3", "socomec", "holding", "37139", "pulse_meter_current_custom_time"),
    Case("socomec_diris_d30_d50_d70", "socomec", "holding", "18444", "inst_measurement_load_1_ph_n_voltage_v1_v"),
    Case("socomec_diris_i31", "socomec", "holding", "18444", "inst_measurement_load_1_ph_n_voltage_v1_v"),
    Case("socomec_diris_u10", "socomec", "holding", "36869", "inst_measurement_network_ph_n_voltage_v1_v"),
    Case("socomec_diris_u20", "socomec", "holding", "36869", "inst_measurement_network_ph_n_voltage_v1_v"),
    Case("socomec_diris_u30", "socomec", "holding", "36867", "inst_measurement_network_system_ph_n_voltage_v"),
    Case("socomec_masterys", "socomec", "holding", "102", "auxiliary_mains_star_voltage_v1_m06_v"),
    Case("socomec_multis_l20_multis_l40", "socomec", "holding", "0", "voltage_l1_v"),
    Case("socomec_netys_pr_netys_rt_itys", "socomec", "holding", "40074", "phase_voltage_ab_v"),
    Case("tense_tpm_05", "tense", "holding", "2001", "l2_thdv"),
    Case("trinity_em9400", "trinity", "holding", "269", "voltage_r_y_angle"),
    Case("trinity_goblin", "trinity", "holding", "239", "system_kw"),
    Case("trinity_infinity", "trinity", "holding", "3059", "eb_kvah"),
    Case("trinity_nf29", "trinity", "holding", "3011", "3_phase_average_amps_a"),
    Case("trinity_powerpro", "trinity", "holding", "211", "avgamps"),
    Case("trinity_xpert", "trinity", "holding", "239", "system_kw"),
    Case("tyco_integra_1630", "tyco", "input", "0", "voltage_l1_n"),
    Case("veris_e23", "veris", "input", "1551", "voltage_line_to_line_u_average_of_active_phases_volt"),
    Case("veris_e34", "veris", "input", "10145", "voltage_l_l_average_of_3_phases_volts"),
    Case("veris_e50", "veris", "input", "6", "voltage_l_l_average_of_3_phases_volt"),
    Case("veris_e51", "veris", "input", "24", "voltage_l_l_average_of_active_phases_yolt"),
    Case("veris_h8035_h8036", "veris", "holding", "268", "voltage_line_to_line_volts"),
    Case("ytl_5300", "ytl", "holding", "14", "l1_voltage"),
    Case("ytl_dds353h_5281_5282_5283", "ytl", "holding", "305", "phase_voltage_v1_v"),
    Case("ziegler_delta_energy", "ziegler", "input", "0", "voltage_l1_n"),
]


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _lines(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_csv_rows_are_unique_read_only_and_sourced(case: Case) -> None:
    paths: list[Path] = sorted(
        (PROTOCOLS / case.folder).glob(f"{case.name}.*_registry_map.csv")
    )
    assert paths
    for path in paths:
        lines: list[dict[str, str]] = _lines(path)
        assert lines[0]["register"].startswith("# SOURCES:")
        rows: list[dict[str, str]] = [
            row for row in lines if not row["register"].startswith("#")
        ]
        names: list[str] = [row["variable_name"] for row in rows]
        assert len(names) == len(set(names)), path.name
        assert {row["writable"] for row in rows} <= {"R", "RD"}, path.name


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_protocol_loads_with_its_anchor(case: Case) -> None:
    descriptor: dict[str, object] = json.loads(
        (PROTOCOLS / case.folder / f"{case.name}.json").read_text(encoding="utf-8")
    )
    assert descriptor[f"send_{case.registry}_register"] is True
    names: set[str] = {
        entry.variable_name
        for entry in _load(case.name).get_registry_map(TYPES[case.registry])
    }
    assert case.variable in names
