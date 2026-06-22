import os
import time
import requests
from datetime import date, timedelta

SERPAPI_KEY = os.environ["SERPAPI_KEY"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

DESTINATIONS = {
    "Athens": "ATH",
    "Larnaca": "LCA",
    "Paphos": "PFO",
    "Rhodes": "RHO",
    "Heraklion": "HER",
    "Sofia": "SOF",
    "Bucharest": "OTP",
    "Budapest": "BUD",
    "Vienna": "VIE",
    "Rome": "FCO",
    "Milan": "MXP",
    "Naples": "NAP",
    "Prague": "PRG",
}

TRIP_LENGTHS_DAYS = [3, 4, 5, 7]
MAX_PRICE_EUR = 180
MAX_DURATION_MINUTES = 240
MAX_DEALS_TO_SEND = 10


def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    response = requests.post(url, json={
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    })
    response.raise_for_status()


def search_google_flights(city, airport_code, departure_date, return_date):
    params = {
        "engine": "google_flights",
        "api_key": SERPAPI_KEY,
        "departure_id": "TLV",
        "arrival_id": airport_code,
        "outbound_date": departure_date,
        "return_date": return_date,
        "currency": "EUR",
        "hl": "en",
        "gl": "il",
        "type": "1",  # 1 = round trip
        "travel_class": "1",  # economy
        "adults": "1",
        "max_duration": str(MAX_DURATION_MINUTES),
        "sort_by": "2",  # price
    }

    response = requests.get("https://serpapi.com/search.json", params=params, timeout=60)
    response.raise_for_status()
    data = response.json()

    if "error" in data:
        print(f"SerpAPI error for TLV → {airport_code}: {data['error']}")
        return []

    raw_flights = []
    raw_flights.extend(data.get("best_flights", []))
    raw_flights.extend(data.get("other_flights", []))

    deals = []

    for flight in raw_flights:
        price = flight.get("price")
        total_duration = flight.get("total_duration")

        if price is None or total_duration is None:
            continue

        if price > MAX_PRICE_EUR:
            continue

        if total_duration > MAX_DURATION_MINUTES:
            continue

        flights = flight.get("flights", [])
        if not flights:
            continue

        airline = flights[0].get("airline", "Unknown airline")
        departure_airport = flights[0].get("departure_airport", {})
        arrival_airport = flights[-1].get("arrival_airport", {})

        departure_time = departure_airport.get("time", "Unknown time")
        arrival_time = arrival_airport.get("time", "Unknown time")

        stops = max(0, len(flights) - 1)

        booking_token = flight.get("booking_token")

        deals.append({
            "city": city,
            "airport": airport_code,
            "departure_date": departure_date,
            "return_date": return_date,
            "price": price,
            "duration_minutes": total_duration,
            "airline": airline,
            "stops": stops,
            "departure_time": departure_time,
            "arrival_time": arrival_time,
            "booking_token": booking_token,
        })

    return deals


def format_duration(minutes):
    hours = minutes // 60
    mins = minutes % 60
    if mins == 0:
        return f"{hours}h"
    return f"{hours}h {mins}m"


def format_deal(deal):
    return (
        f"✈️ <b>{deal['city']} ({deal['airport']})</b>\n"
        f"Dates: {deal['departure_date']} → {deal['return_date']}\n"
        f"Return price: €{deal['price']}\n"
        f"Duration: {format_duration(deal['duration_minutes'])}\n"
        f"Airline: {deal['airline']}\n"
        f"Stops: {deal['stops']}\n"
    )


def main():
    all_deals = []
    today = date.today()

    for days_ahead in range(14, 91, 7):
        departure = today + timedelta(days=days_ahead)

        for trip_length in TRIP_LENGTHS_DAYS:
            return_day = departure + timedelta(days=trip_length)

            for city, airport_code in DESTINATIONS.items():
                deals = search_google_flights(
                    city=city,
                    airport_code=airport_code,
                    departure_date=departure.isoformat(),
                    return_date=return_day.isoformat(),
                )
                all_deals.extend(deals)

                # Be polite to the API and avoid rate spikes.
                time.sleep(1)

    all_deals.sort(key=lambda deal: deal["price"])

    if not all_deals:
        send_telegram("No incredible TLV → Europe return-flight deals found today.")
        return

    message = "🔥 <b>TLV → Europe return-flight deals under 4h</b>\n\n"

    for deal in all_deals[:MAX_DEALS_TO_SEND]:
        message += format_deal(deal) + "\n"

    send_telegram(message)


if __name__ == "__main__":
    main()