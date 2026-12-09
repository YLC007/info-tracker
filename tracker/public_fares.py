"""Extract displayed CNY round-trip quotes from a dated public search page."""
import re
from html.parser import HTMLParser
from urllib.parse import urlencode

from .sources import signature

AIRPORTS = {'PVG':'Shanghai Pudong International Airport','SHA':'Shanghai Hongqiao International Airport'}


class Labels(HTMLParser):
    def __init__(self):
        super().__init__()
        self.labels = []

    def handle_starttag(self, tag, attrs):
        label = dict(attrs).get('aria-label')
        if label:
            self.labels.append(label)


def best_quote(html, depart, back, origin):
    page = Labels()
    page.feed(html)
    expected = f'Track prices from Shanghai to Singapore departing {depart} and returning {back}'
    if expected not in page.labels:
        raise ValueError('Cannot verify the route and both travel dates')
    quotes = []
    for label in page.labels:
        match = re.match(r'From ([0-9,]+) Chinese yuan round trip total\. ', label)
        if (match and f'Leaves {AIRPORTS[origin]} at ' in label
                and 'arrives at Singapore Changi Airport at ' in label):
            amount = int(match[1].replace(',',''))
            if amount > 0:
                quotes.append((amount,label))
    if not quotes:
        raise ValueError('No verifiable CNY round-trip quote on this page')
    return min(quotes)


def public_fare(trip, origin):
    try:
        from fast_flights import create_query, FlightQuery, Passengers
        from fast_flights.fetcher import fetch_flights_html
    except ImportError as exc:
        raise RuntimeError('Use the project Python 3.12 venv with requirements-flights.txt') from exc
    if trip.get('currency','CNY') != 'CNY' or trip.get('adults',1) != 1:
        raise ValueError('Public page adapter supports one adult, CNY only')
    depart, back = trip['departure_date'],trip['return_date']
    stops = 0 if trip.get('non_stop') else None
    q = create_query(flights=[FlightQuery(depart, origin, 'SIN', max_stops=stops),
                              FlightQuery(back, 'SIN', origin, max_stops=stops)],
                     currency='CNY',language='en',trip='round-trip',seat='economy',passengers=Passengers(adults=1))
    amount, detail = best_quote(fetch_flights_html(q),depart,back,origin)
    params = dict(origin=origin,destination='SIN',departure_date=depart,return_date=back,
                  adults=1,currency='CNY',non_stop=bool(trip.get('non_stop')),seat='economy')
    return [dict(id=signature(params),query=params,available=True,total=str(amount),currency='CNY',
                 description=detail,url='https://www.google.com/travel/flights/search?'+urlencode(q.params()))]
