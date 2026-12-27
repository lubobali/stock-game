"""Which companies are in the same business: for the question about different kinds of business.

The source is the official industry (GICS) of each company, from the lists of the S&P 500 (version
1392937500), the S&P 400 (1393429977) and the S&P 600 on Wikipedia, read on December 27, 2026.
"""

from collections.abc import Collection

# By sector and industry.
INDUSTRIES: dict[tuple[str, str], tuple[str, ...]] = {
    ("Communication Services", "Integrated Telecommunication Services"): ("VZ",),
    ("Communication Services", "Interactive Home Entertainment"): ("TTWO",),
    ("Communication Services", "Interactive Media & Services"): ("GOOGL", "META"),
    ("Communication Services", "Movies & Entertainment"): ("DIS", "LYV", "NFLX"),
    ("Communication Services", "Wireless Telecommunication Services"): ("TMUS",),
    ("Consumer Discretionary", "Apparel Retail"): ("ROST", "TJX"),
    ("Consumer Discretionary", "Apparel, Accessories & Luxury Goods"): ("LULU", "NKE"),
    ("Consumer Discretionary", "Automobile Manufacturers"): ("F", "GM", "TSLA"),
    ("Consumer Discretionary", "Broadline Retail"): ("AMZN", "EBAY", "M"),
    ("Consumer Discretionary", "Computer & Electronics Retail"): ("BBY",),
    ("Consumer Discretionary", "Consumer Electronics"): ("GRMN",),
    ("Consumer Discretionary", "Home Improvement Retail"): ("HD", "LOW"),
    ("Consumer Discretionary", "Hotels, Resorts & Cruise Lines"): (
        "BKNG",
        "CCL",
        "EXPE",
        "MAR",
        "RCL",
    ),
    ("Consumer Discretionary", "Leisure Products"): ("HAS", "MAT"),
    ("Consumer Discretionary", "Motorcycle Manufacturers"): ("HOG",),
    ("Consumer Discretionary", "Other Specialty Retail"): ("ULTA",),
    ("Consumer Discretionary", "Restaurants"): ("CMG", "DPZ", "MCD", "SBUX", "YUM"),
    ("Consumer Staples", "Consumer Staples Merchandise Retail"): (
        "COST",
        "DG",
        "DLTR",
        "TGT",
        "WMT",
    ),
    ("Consumer Staples", "Food Retail"): ("KR",),
    ("Consumer Staples", "Household Products"): ("CL", "CLX", "KMB"),
    ("Consumer Staples", "Packaged Foods & Meats"): ("GIS", "HSY", "MDLZ"),
    ("Consumer Staples", "Personal Care Products"): ("EL", "PG"),
    ("Consumer Staples", "Soft Drinks & Non-alcoholic Beverages"): ("KO", "MNST", "PEP"),
    ("Energy", "Integrated Oil & Gas"): ("CVX", "XOM"),
    ("Energy", "Oil & Gas Exploration & Production"): ("COP",),
    ("Financials", "Asset Management & Custody Banks"): ("BLK",),
    ("Financials", "Consumer Finance"): ("AXP",),
    ("Financials", "Diversified Banks"): ("BAC", "C", "JPM", "WFC"),
    ("Financials", "Investment Banking & Brokerage"): ("GS", "MS", "SCHW"),
    ("Financials", "Transaction & Payment Processing Services"): ("MA", "PYPL", "V"),
    ("Health Care", "Biotechnology"): ("AMGN", "GILD"),
    ("Health Care", "Health Care Equipment"): ("ABT",),
    ("Health Care", "Health Care Services"): ("CVS",),
    ("Health Care", "Managed Health Care"): ("UNH",),
    ("Health Care", "Pharmaceuticals"): ("JNJ", "LLY"),
    ("Industrials", "Aerospace & Defense"): ("BA", "LMT"),
    ("Industrials", "Agricultural & Farm Machinery"): ("DE",),
    ("Industrials", "Air Freight & Logistics"): ("UPS",),
    ("Industrials", "Construction Machinery & Heavy Transportation Equipment"): ("CAT",),
    ("Industrials", "Passenger Airlines"): ("AAL", "DAL", "LUV", "UAL"),
    ("Industrials", "Rail Transportation"): ("UNP",),
    ("Information Technology", "Application Software"): ("ADBE", "CRM", "INTU", "ORCL"),
    ("Information Technology", "Communications Equipment"): ("CSCO",),
    ("Information Technology", "Semiconductors"): ("AMD", "AVGO", "INTC", "MU", "NVDA", "QCOM"),
    ("Information Technology", "Systems Software"): ("MSFT",),
    ("Information Technology", "Technology Hardware, Storage & Peripherals"): ("AAPL", "HPQ"),
}
# Only industries that a player knows without a word of explanation. "Hotels, Resorts & Cruise
# Lines" is not one: it has ships and websites.
ASKED = {
    "Apparel Retail",
    "Apparel, Accessories & Luxury Goods",
    "Automobile Manufacturers",
    "Consumer Staples Merchandise Retail",
    "Diversified Banks",
    "Home Improvement Retail",
    "Household Products",
    "Integrated Oil & Gas",
    "Leisure Products",
    "Packaged Foods & Meats",
    "Passenger Airlines",
    "Pharmaceuticals",
    "Restaurants",
    "Semiconductors",
    "Soft Drinks & Non-alcoholic Beverages",
    "Transaction & Payment Processing Services",
}
# Our own choice: these are in different sectors, but a player may call them the same business.
SAME_FOR_MANY = (
    {  # Shops
        "Apparel Retail",
        "Broadline Retail",
        "Computer & Electronics Retail",
        "Consumer Staples Merchandise Retail",
        "Food Retail",
        "Health Care Services",
        "Home Improvement Retail",
        "Other Specialty Retail",
    },
    {  # Food and drinks
        "Food Retail",
        "Packaged Foods & Meats",
        "Restaurants",
        "Soft Drinks & Non-alcoholic Beverages",
    },
    {"Hotels, Resorts & Cruise Lines", "Passenger Airlines"},  # Travel
    {"Household Products", "Personal Care Products", "Pharmaceuticals"},  # Johnson & Johnson
    {"Interactive Home Entertainment", "Leisure Products", "Movies & Entertainment"},  # Fun
    {  # Vehicles
        "Agricultural & Farm Machinery",
        "Automobile Manufacturers",
        "Construction Machinery & Heavy Transportation Equipment",
    },
    {"Broadline Retail", "Consumer Electronics", "Interactive Media & Services", "Semiconductors"},
)

_PLACE = {stock: place for place, stocks in INDUSTRIES.items() for stock in stocks}


def industry_of(stock: str) -> str | None:
    return _PLACE[stock][1] if stock in _PLACE else None


def alike(stocks: Collection[str]) -> dict[str, list[str]]:
    """Companies outside these stocks that are in the business of exactly one of them, by stock.

    The other stocks are in another sector, and not in a business that looks the same to many.
    """
    if any(stock not in _PLACE for stock in stocks):
        return {}
    found = {}
    for stock in stocks:
        place = _PLACE[stock]
        rest = [_PLACE[other] for other in stocks if other != stock]
        if place[1] in ASKED and not any(_similar(place, other) for other in rest):
            found[stock] = [other for other in INDUSTRIES[place] if other != stock]
    return {stock: others for stock, others in found.items() if others}


def _similar(one: tuple[str, str], two: tuple[str, str]) -> bool:
    return one[0] == two[0] or any({one[1], two[1]} <= group for group in SAME_FOR_MANY)
