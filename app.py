import json
from pathlib import Path

import branca.colormap as cm
import folium
import pandas as pd
import streamlit as st
from streamlit.components.v1 import iframe
from streamlit_folium import st_folium

st.set_page_config(page_title="RDN Forest Carbon at Risk", layout="wide")

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
IMAGE_DIR = BASE_DIR / "images"

CARBON_FIRE = DATA_DIR / "carbon_fire_combined_simplified.geojson"
PSTA = DATA_DIR / "psta_fire_risk_simplified.geojson"
CMD_IMAGE = IMAGE_DIR / "climate_cmd.png"

ARCGIS_CARBON_MAP = "https://ucd-cpe.maps.arcgis.com/apps/mapviewer/index.html?webmap=22628c082f2f451a8c48fde45e454e8f"


@st.cache_data
def load_geojson(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data
def feature_table(path):
    data = load_geojson(path)
    rows = [feat.get("properties", {}) for feat in data.get("features", [])]
    return pd.DataFrame(rows)


def filtered_geojson(data, min_carbon=150, threat_classes=("High", "Extreme")):
    features = []

    for feat in data.get("features", []):
        p = feat.get("properties", {})
        carbon = p.get("Carbon_tC_ha")
        threat = p.get("FIRE_THREAT_CLASS_DESC")

        try:
            carbon_ok = carbon is not None and float(carbon) >= min_carbon
        except Exception:
            carbon_ok = False

        if carbon_ok and threat in threat_classes:
            features.append(feat)

    return {"type": "FeatureCollection", "features": features}


def make_map(layer_choice, min_carbon=150):
    m = folium.Map(location=[49.18, -124.15], zoom_start=9, tiles="CartoDB positron")

    if layer_choice == "PSTA wildfire threat":
        data = load_geojson(PSTA)

        colors = {
            "Low": "#ffffb2",
            "Moderate": "#fd8d3c",
            "High": "#e31a1c",
            "Extreme": "#800026",
            "Water": "#bdbdbd",
            "No Data (Private Land)": "#d9d9d9",
            "No Data (Private Managed Forest Land)": "#969696",
        }

        def style_function(feature):
            threat = feature["properties"].get("FIRE_THREAT_CLASS_DESC", "")
            return {
                "fillColor": colors.get(threat, "#cccccc"),
                "color": "#555555",
                "weight": 0.3,
                "fillOpacity": 0.65,
            }

        tooltip = folium.GeoJsonTooltip(
            fields=["FIRE_THREAT_CLASS_DESC"],
            aliases=["Wildfire threat:"],
            sticky=False,
        )

        folium.GeoJson(
            data,
            name="PSTA wildfire threat",
            style_function=style_function,
            tooltip=tooltip,
        ).add_to(m)

        legend_html = """
        <div style="position: fixed; bottom: 40px; left: 40px; z-index:9999;
        background: white; padding: 10px; border: 1px solid #999; font-size: 13px;">
        <b>PSTA wildfire threat</b><br>
        <span style="background:#ffffb2;padding:2px 10px"></span> Low<br>
        <span style="background:#fd8d3c;padding:2px 10px"></span> Moderate<br>
        <span style="background:#e31a1c;padding:2px 10px"></span> High<br>
        <span style="background:#800026;padding:2px 10px"></span> Extreme<br>
        <span style="background:#969696;padding:2px 10px"></span> No Data / private land
        </div>
        """

        m.get_root().html.add_child(folium.Element(legend_html))

    else:
        base = load_geojson(CARBON_FIRE)
        data = filtered_geojson(base, min_carbon=min_carbon)

        colormap = cm.linear.YlOrRd_09.scale(min_carbon, 570)
        colormap.caption = f"Carbon density in priority areas (tC/ha), threshold ≥ {min_carbon}"

        def style_function(feature):
            carbon = feature["properties"].get("Carbon_tC_ha") or min_carbon
            return {
                "fillColor": colormap(float(carbon)),
                "color": "#222222",
                "weight": 0.4,
                "fillOpacity": 0.75,
            }

        tooltip = folium.GeoJsonTooltip(
            fields=["Carbon_tC_ha", "FIRE_THREAT_CLASS_DESC", "CO2e_t_ha", "Area_Ha"],
            aliases=[
                "Carbon density (tC/ha):",
                "Wildfire threat:",
                "CO₂e density (tCO₂e/ha):",
                "Area (ha):",
            ],
            sticky=False,
        )

        folium.GeoJson(
            data,
            name="High carbon / high wildfire risk",
            style_function=style_function,
            tooltip=tooltip,
        ).add_to(m)

        colormap.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    return m


st.title("RDN Forest Carbon-at-Risk Decision-Support Tool")
st.caption("Regional District of Nanaimo | Forest carbon density, wildfire threat, and priority areas")

tab1, tab2, tab3, tab4 = st.tabs(
    ["Overview", "Interactive map", "Climate context", "About"]
)


with tab1:
    st.subheader("Purpose")

    st.write(
        "This screening-level decision-support tool identifies forest carbon assets that overlap "
        "with elevated wildfire threat in the Regional District of Nanaimo."
    )

    c1, c2, c3 = st.columns(3)

    df = feature_table(CARBON_FIRE)
    high_extreme = df[df["FIRE_THREAT_CLASS_DESC"].isin(["High", "Extreme"])]
    priority = high_extreme[high_extreme["Carbon_tC_ha"] >= 150]

    c1.metric("Polygons in combined layer", f"{len(df):,}")
    c2.metric("High / Extreme wildfire polygons", f"{len(high_extreme):,}")
    c3.metric("Priority polygons ≥150 tC/ha", f"{len(priority):,}")

    st.info(
        "The future climate projection is included as contextual information only and is not used "
        "in the carbon-at-risk overlay."
    )


with tab2:
    st.sidebar.header("Map controls")

    layer_choice = st.sidebar.radio(
        "Display layer",
        [
            "Forest carbon density map",
            "PSTA wildfire threat",
            "Carbon-at-risk priority areas",
        ],
    )

    min_carbon = st.sidebar.slider(
        "Priority carbon threshold (tC/ha)",
        100,
        250,
        150,
        10,
    )

    if layer_choice == "Forest carbon density map":
        st.subheader("Forest carbon density")
        st.write(
            "Embedded ArcGIS Online map showing forest carbon density across the study area."
        )
        iframe(ARCGIS_CARBON_MAP, height=700, scrolling=True)

    else:
        st.subheader(layer_choice)

        if layer_choice == "Carbon-at-risk priority areas":
            st.write(
                "Priority areas are shown where higher forest carbon density overlaps with "
                "High or Extreme PSTA wildfire threat."
            )
        else:
            st.write("PSTA wildfire threat clipped to the Regional District of Nanaimo boundary.")

        st_folium(make_map(layer_choice, min_carbon), height=700, use_container_width=True)


with tab3:
    st.subheader("Future climate context")

    st.write(
        "Projected Climate Moisture Deficit (CMD) for 2041–2070 under SSP5-8.5 is presented "
        "as regional context for increasing vegetation drying and wildfire-conducive conditions. "
        "It was not incorporated as an operational layer because future climate projections were "
        "outside the scope of the screening-level overlay."
    )

    if CMD_IMAGE.exists():
        st.image(
            str(CMD_IMAGE),
            caption="Projected Climate Moisture Deficit (CMD), SSP5-8.5, 2041–2070.",
            use_container_width=True,
        )
    else:
        st.warning(
            "The climate projection image was not found. Make sure the file is saved as "
            "images/climate_cmd.png."
        )


with tab4:
    st.subheader("Data and method")

    st.markdown(
        """
        **Forest carbon:** hybrid VRI–SCANFI aboveground biomass estimates converted to carbon using a 0.47 carbon fraction.  

        **Wildfire threat:** Provincial Strategic Threat Analysis (PSTA) wildfire threat layer.  

        **Carbon-at-risk:** overlay of forest carbon density with PSTA wildfire threat to identify high-carbon areas exposed to elevated wildfire threat.  

        **Climate context:** ClimateBC projected Climate Moisture Deficit, SSP5-8.5, 2041–2070.
        """
    )