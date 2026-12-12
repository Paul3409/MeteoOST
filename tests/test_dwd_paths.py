from datetime import datetime, timezone

from meteoost.data.dwd_icon import _field_url, _parse_run_listing, _specifications


def test_current_dwd_v1_path_uses_zero_lead_and_pressure_pa():
    run = datetime(2026, 12, 12, 0, tzinfo=timezone.utc)
    url = _field_url("T", run, 100, 85000)
    assert "/weather/nwp/v1/m/icon/p/T/lvt1/100/lv1/85000/" in url
    assert "/r/2026-12-12T00%3A00/s/PT000H00M.grib2" in url


def test_surface_field_path_uses_zero_lead():
    run = datetime(2026, 12, 12, 6, tzinfo=timezone.utc)
    url = _field_url("PMSL", run)
    assert url.endswith("/r/2026-12-12T06%3A00/s/PT000H00M.grib2")


def test_run_listing_parser_sorts_newest_first():
    html = '''<a href="2026-12-11T18%3A00/">18</a>
              <a href="2026-12-12T00%3A00/">00</a>
              <a href="../">up</a>'''
    runs = _parse_run_listing(html)
    assert runs[0] == datetime(2026, 12, 12, 0, tzinfo=timezone.utc)


def test_start_specifications_use_rh_and_only_confirmed_parameters():
    specs = _specifications()
    assert specs["RH_850hPa"][0] == "RELHUM"
    assert specs["MSLP"][3] == 101
    assert specs["CLOUD_TOTAL"][3] == 1
    assert "OMEGA_500hPa" not in specs
    assert not any(key.startswith("QV_") for key in specs)


def test_surface_fields_use_direct_parameter_path_but_check_height_metadata():
    specs = _specifications()
    run = datetime(2026, 12, 12, 0, tzinfo=timezone.utc)
    param, url_type, url_level, grib_type, grib_level, _ = specs["T2M"]
    assert _field_url(param, run, url_type, url_level).endswith(
        "/p/T_2M/r/2026-12-12T00%3A00/s/PT000H00M.grib2"
    )
    assert grib_type == 103 and grib_level == 2
    for key, height in (("U10", 10), ("V10", 10)):
        _, url_type, url_level, grib_type, grib_level, _ = specs[key]
        assert url_type is None and url_level is None
        assert grib_type == 103 and grib_level == height


def test_pressure_level_specs_are_encoded_in_pascal():
    specs = _specifications()
    assert specs["T_850hPa"][2] == 85000
    assert specs["T_500hPa"][2] == 50000
