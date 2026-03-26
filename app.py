import streamlit as st
import pandas as pd
import requests
import joblib
import folium
import polyline
from streamlit_folium import st_folium

# ---------------------------
# CONFIG
# ---------------------------
ORS_API_KEY = "YOUR_ORS_API_KEY"   # 🔑 PUT YOUR KEY HERE

model = joblib.load("route_model.pkl")

cities = {
    "Trivandrum": "8.5241,76.9366",
    "Kochi": "9.9312,76.2673",
    "Chennai": "13.0827,80.2707",
    "Bangalore": "12.9716,77.5946"
}

# ---------------------------
# ORS FUNCTION
# ---------------------------
def get_routes(source, destination):
    url = "https://api.openrouteservice.org/v2/directions/driving-car"

    headers = {
        "Authorization": ORS_API_KEY,
        "Content-Type": "application/json"
    }

    body = {
        "coordinates": [
            list(map(float, source.split(",")))[::-1],
            list(map(float, destination.split(",")))[::-1]
        ]
    }

    res = requests.post(url, json=body, headers=headers)

    if res.status_code != 200:
        return []

    data = res.json()

    routes = []
    for r in data["routes"]:
        routes.append({
            "distance": round(r["summary"]["distance"] / 1000, 2),
            "geometry": r["geometry"],
            "traffic": "Moderate",
            "charging": "Yes",
            "source": source,
            "destination": destination
        })

    return routes

# ---------------------------
# BATTERY SIMULATION
# ---------------------------
def simulate_battery(route, battery):
    points = polyline.decode(route["geometry"])
    total_distance = route["distance"]

    consumption = 1 / 1.5
    current = battery

    battery_list = []
    distance_list = []

    step = total_distance / len(points)

    for i in range(len(points)):
        current -= step * consumption
        battery_list.append(max(current, 0))
        distance_list.append(i * step)

    return battery_list, distance_list, points

# ---------------------------
# SCORING
# ---------------------------
def score_routes(routes):
    scores = []

    for r in routes:
        df = pd.DataFrame({
            "distance_km": [r["distance"]],
            "traffic_condition": [1],
            "road_condition": [1],
            "charging_station": [1]
        })

        score = model.predict_proba(df)[0][1]
        scores.append(score)

    return scores

# ---------------------------
# UI
# ---------------------------
st.title("🚗 EV Smart Guide (Cloud Version)")

col1, col2, col3 = st.columns(3)

source = col1.selectbox("Source", list(cities.keys()))
destination = col2.selectbox("Destination", list(cities.keys()))
battery = col3.slider("Battery (%)", 20, 100, 80)

if st.button("🚀 Find Route"):

    if source == destination:
        st.error("Source and destination must be different")
        st.stop()

    routes = get_routes(cities[source], cities[destination])

    if not routes:
        st.error("No routes found")
        st.stop()

    # create variations
    r1 = routes[0]
    r2 = r1.copy()
    r2["distance"] *= 1.2
    r2["traffic"] = "Low"

    r3 = r1.copy()
    r3["distance"] *= 0.9
    r3["traffic"] = "Heavy"
    r3["charging"] = "No"

    routes = [r1, r2, r3]

    scores = score_routes(routes)
    best = scores.index(max(scores))

    st.subheader("📊 Route Comparison")

    cols = st.columns(3)

    for i, col in enumerate(cols):
        col.write(f"### Route {chr(65+i)}")
        col.metric("Distance", f"{round(routes[i]['distance'],2)} km")
        col.metric("Traffic", routes[i]["traffic"])
        col.metric("Charging", routes[i]["charging"])
        col.write(f"Score: {round(scores[i],2)}")

        if i == best:
            col.success("⭐ Best Route")

    # ---------------------------
    # MAP
    # ---------------------------
    st.subheader("🗺 Best Route Map")

    best_route = routes[best]

    battery_list, distance_list, points = simulate_battery(best_route, battery)

    src_lat, src_lon = map(float, best_route["source"].split(","))
    dst_lat, dst_lon = map(float, best_route["destination"].split(","))

    m = folium.Map(location=[src_lat, src_lon], zoom_start=6)

    folium.Marker([src_lat, src_lon], tooltip="Start").add_to(m)
    folium.Marker([dst_lat, dst_lon], tooltip="End").add_to(m)

    folium.PolyLine(points).add_to(m)

    st_folium(m, width=700, height=400)

    # ---------------------------
    # GRAPH
    # ---------------------------
    st.subheader("📈 Battery vs Distance")

    df = pd.DataFrame({
        "Distance": distance_list,
        "Battery": battery_list
    })

    st.line_chart(df.set_index("Distance"))

    st.success(f"Final Battery: {round(battery_list[-1],2)}%")