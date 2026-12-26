"""v2.1.1-beta.17: HDR and Atmos from the media server or the file name, and the next air date."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CONFIG_DIR", tempfile.mkdtemp())

PLEX = """<MediaContainer><Video ratingKey="1" duration="7200000"><Media aspectRatio="2.39">
<Part><Stream streamType="1" displayTitle="4K DoVi/HDR10 (HEVC Main 10)" DOVIPresent="1" colorTrc="smpte2084"/>
<Stream streamType="2" displayTitle="English (TRUEHD 7.1)" extendedDisplayTitle="English (TrueHD Atmos 7.1)"/>
</Part></Media></Video></MediaContainer>"""


def test_plex_hdr_atmos():
    from backend.item_facts import from_plex_xml
    out = from_plex_xml(PLEX)
    assert out["hdr"] == "dolby_vision" and out["hdr_text"] == "Dolby Vision" and out["atmos"] == "yes", out
    plain = from_plex_xml(PLEX.replace(' DOVIPresent="1"', "").replace("DoVi/", "").replace("Atmos ", ""))
    assert plain["hdr"] == "hdr10" and plain["atmos"] == "no", plain


def test_jellyfin_hdr_atmos():
    from backend.item_facts import from_jellyfin_item
    out = from_jellyfin_item({"MediaStreams": [{"Type": "Video", "VideoRangeType": "HDR10Plus"},
                                               {"Type": "Audio", "Profile": "Dolby TrueHD + Dolby Atmos"}]})
    assert out["hdr"] == "hdr10plus" and out["atmos"] == "yes"
    out = from_jellyfin_item({"MediaStreams": [{"Type": "Video", "VideoRangeType": "SDR"}, {"Type": "Audio", "Profile": "LC"}]})
    assert out["hdr"] == "sdr" and out["atmos"] == "no"


def test_file_name():
    from backend.item_facts import quality_from_path
    assert quality_from_path("/m/Dune (2021) {imdb-tt1} [Bluray-2160p][DV HDR10][TrueHD Atmos 7.1]-GRP.mkv") == {
        "hdr": "dolby_vision", "hdr_text": "Dolby Vision", "atmos": "yes"}
    assert quality_from_path("/m/Movie [Bluray-2160p][HDR10+][DTS-HD MA 5.1].mkv")["hdr"] == "hdr10plus"
    assert quality_from_path("/m/Movie [Bluray-1080p][x264].mkv") == {}


def test_next_air():
    from backend.overlay_engine import next_air_fields
    assert next_air_fields("2026-12-28", "2026-12-26") == {"next_air_date": "2026-12-28", "days_to_next_air": 2, "next_air": "Monday"}
    assert next_air_fields("2027-01-12", "2026-12-26")["next_air"] == "Jan 12"
    assert next_air_fields("2026-12-27", "2026-12-26")["next_air"] == "tomorrow"
    assert next_air_fields("2026-12-20", "2026-12-26") == {}


if __name__ == "__main__":
    for t in (test_plex_hdr_atmos, test_jellyfin_hdr_atmos, test_file_name, test_next_air):
        t()
    print("4/4 passed")
