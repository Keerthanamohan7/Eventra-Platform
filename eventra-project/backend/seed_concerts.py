import os
import re
from datetime import datetime, timedelta
from html import escape
from extensions import db
from models import User, Venue, Artist, Event, EventTicketTier, Coupon

POSTER_DIR = os.path.join(os.path.dirname(__file__), "uploads", "posters")

VENUES_DATA = [
    ("Marine Arena", "Kochi", "Marine Drive, Ernakulam", 9.98, 76.28, 80, "Parking,Food court,Wheelchair access,AC"),
    ("Skyline Auditorium", "Bengaluru", "MG Road, Bengaluru", 12.97, 77.59, 80, "Parking,Cloakroom,Bar,AC"),
    ("Harbour Dome", "Mumbai", "Bandra Kurla Complex, Mumbai", 19.07, 72.88, 80, "Metro nearby,Food court,VIP lounge"),
    ("Capital Hall", "Thiruvananthapuram", "Kowdiar, Thiruvananthapuram", 8.52, 76.94, 80, "Parking,AC,Wheelchair access"),
    ("Kozhikode Beach Amphitheatre", "Kozhikode", "Beach Road, Kozhikode", 11.2588, 75.7804, 80, "Open air,Food stalls,Parking"),
    ("Coromandel Open Arena", "Chennai", "ECR, Neelankarai, Chennai", 12.9491, 80.2580, 80, "Parking,Food court,VIP lounge"),
    ("HITEX Music Pavilion", "Hyderabad", "Madhapur, Hyderabad", 17.4695, 78.3772, 80, "Metro nearby,Parking,Food court,AC"),
    ("Gachibowli Outdoor Stadium", "Hyderabad", "Gachibowli, Hyderabad", 17.4459, 78.3471, 80, "Parking,Medical bay,Food court"),
    ("Mahalaxmi Race Course", "Mumbai", "Mahalaxmi, Mumbai", 18.9822, 72.8206, 80, "Rail nearby,Food court,VIP lounge"),
    ("NICE Grounds", "Bengaluru", "Madavara, Tumkur Road, Bengaluru", 13.0623, 77.4754, 80, "Metro nearby,Parking,Food court"),
    ("Bengaluru LIVE Grounds", "Bengaluru", "Whitefield Outer Ring, Bengaluru", 12.9698, 77.7499, 80, "Parking,Food court,VIP lounge"),
    ("Indira Gandhi Arena", "Delhi", "IP Estate, New Delhi", 28.6341, 77.2485, 80, "Metro nearby,AC,Wheelchair access,Parking"),
    ("Yashobhoomi (IICC)", "Delhi", "Sector 25, Dwarka, New Delhi", 28.5535, 77.0588, 80, "Metro nearby,AC,VIP lounge,Food court"),
    ("Siri Fort Auditorium", "Delhi", "August Kranti Marg, New Delhi", 28.5530, 77.2156, 80, "AC,Parking,Wheelchair access"),
    ("Koregaon Amphitheatre", "Pune", "Koregaon Park, Pune", 18.5362, 73.8940, 80, "Parking,Food court,Open air"),
    ("Mahalakshmi Lawns Pune", "Pune", "Nagar Road, Yerwada, Pune", 18.5529, 73.9030, 80, "Parking,Food court,VIP lounge"),
    ("Salt Lake Arena", "Kolkata", "Sector III, Salt Lake, Kolkata", 22.5689, 88.4093, 80, "Metro nearby,Parking,Food court"),
    ("Park Street Heritage Hall", "Kolkata", "Park Street, Kolkata", 22.5513, 88.3526, 80, "Metro nearby,AC,Cloakroom"),
]

ARTISTS_DATA = [
    ("Arijit Singh", "Bollywood / Playback", "Celebrated Indian playback vocalist known for soulful live arena tours across India.", "Tum Hi Ho,Kesariya,Channa Mereya"),
    ("Shreya Ghoshal", "Bollywood / Classical", "Renowned Indian vocalist performing Bollywood, classical, and regional hits worldwide.", "Teri Meri,Deewani Mastani,Mere Dholna"),
    ("ENHYPEN", "K-pop", "Global K-pop boy group headlining Weverse Con Festival India 2027.", "Bite Me,Sweet Venom,XO"),
    ("TXT (TOMORROW X TOGETHER)", "K-pop", "Chart-topping South Korean group blending pop, rock, and synth performances.", "Deja Vu,0X1=LOVESONG,Sugar Rush Ride"),
    ("LE SSERAFIM", "K-pop", "Dynamic K-pop girl group performing high-energy choreography and anthems.", "ANTIFRAGILE,UNFORGIVEN,CRAZY"),
    ("Foo Fighters", "International Rock", "Grammy-winning American rock band making their historic India tour debut.", "Everlong,The Pretender,Learn to Fly"),
    ("Limp Bizkit & Global Acts", "Multi-Genre / Rock & Indie", "Lollapalooza India 2027 headliner collective spanning rock, pop, and Indian indie.", "Break Stuff,Breakthrough,Indie Anthems"),
    ("Thaikkudam Pulse Collective", "Malayalam / Fusion [DEMO]", "Fictional demo Malayalam fusion collective blending folk percussions and modern guitars.", "Backwater Groove,Monsoon Tides,Kochi Lights"),
    ("Kozhikode Waves", "Malayalam / Folk [DEMO]", "Fictional demo regional coastal band celebrating Malabar melodies.", "Beypore Breeze,Malabar Rain,Calicut Sunset"),
    ("Kaveri Collective", "Tamil Live [DEMO]", "Fictional demo Tamil live band mixing Kollywood grooves with contemporary pop.", "Marina Echo,Madras Rhythm,Coromandel Soul"),
    ("Charminar Strings", "Telugu Live [DEMO]", "Fictional demo Hyderabad live act performing upbeat Telugu melodies.", "Deccan Beats,Banjara Nights,Hussain Sagar"),
    ("Sahyadri Swara", "Kannada Live [DEMO]", "Fictional demo Bengaluru ensemble celebrating modern Kannada rock and melody.", "Namma Bengaluru,Kaveri Flow,Lalbagh Dawn"),
    ("Vidwan Raghavendra & Ensemble", "Classical & Instrumental [DEMO]", "Fictional demo Carnatic-Hindustani instrumental ensemble.", "Raga Bhairavi,Veena Dawn,Flute Cascade"),
    ("Nila Acoustic Project", "Acoustic / Indie [DEMO]", "Fictional demo unplugged duo performing intimate Malayalam and English sets.", "Paper Lanterns,Warm Rain,Quiet Harbour"),
    ("Minjae Park", "Korean Solo / Pop [DEMO]", "Fictional demo Korean solo vocalist performing Seoul pop ballads and dance tracks.", "Midnight Han River,Seoul Glow,Starlight"),
    ("Clara Vance", "Western Pop [DEMO]", "Fictional demo international pop singer-songwriter.", "Neon Skyline,Golden Hour,Echoes"),
    ("Voltage Horizon", "Alternative Rock [DEMO]", "Fictional demo alt-rock four-piece known for high-voltage arena riffs.", "Static Pulse,Chrome Skies,Overdrive"),
    ("Paper Monsoon", "Indie [DEMO]", "Fictional demo Pune indie rock & synth outfit.", "Sahyadri Mist,Old Bookshop,Dusk"),
    ("DJ Aurex", "EDM / International DJ [DEMO]", "Fictional demo electronic DJ and festival producer.", "Hyperdrive,Laser Dawn,Subsonic"),
    ("MC Rudra & Rhyme Syndicate", "Hip-Hop & Rap [DEMO]", "Fictional demo bilingual Hindi-English hip-hop crew.", "Street Verse,Mumbai Rain,Mic Check"),
    ("The Velvet Brass Quartet", "Jazz & Blues [DEMO]", "Fictional demo Park Street jazz and blues quartet.", "Midnight Tram,Brass Note,Blue Velvet"),
    ("Royal Philharmonic Ensemble", "Orchestra / Instrumental [DEMO]", "Fictional demo symphonic orchestra collaborating with Sufi fusion acts.", "Sufi Overture,Strings of Delhi,Moonlit Raga"),
    ("Campus Collective", "College / Multi-Genre [DEMO]", "Fictional demo inter-collegiate indie and pop collective.", "Quad Session,Final Bell,Festival Lights"),
]

# (title, category, genre, language, venue_name, starts_at_str, base_price, artist_names, trending, is_demo, palette, desc)
CONCERTS_DATA = [
    # Verified 2027 Real Tours & Festivals
    (
        "Arijit Singh – India Tour 2027 (Mumbai)",
        "Music", "Bollywood / Playback", "Hindi", "Mahalaxmi Race Course",
        "2027-02-20 19:00:00", 2500, ["Arijit Singh"], True, False, ("#e11d48", "#7c3aed"),
        "Official 2027 Mumbai stadium stop of Arijit Singh's 9-city India Tour at Mahalaxmi Race Course."
    ),
    (
        "Arijit Singh – India Tour 2027 (Bengaluru)",
        "Music", "Bollywood / Playback", "Hindi", "NICE Grounds",
        "2027-03-13 19:00:00", 2500, ["Arijit Singh"], True, False, ("#db2777", "#6d28d9"),
        "Official 2027 Bengaluru concert stop of Arijit Singh's nationwide arena tour at NICE Grounds."
    ),
    (
        "Arijit Singh – India Tour 2027 (Hyderabad)",
        "Music", "Bollywood / Playback", "Hindi", "Gachibowli Outdoor Stadium",
        "2027-05-15 19:00:00", 2500, ["Arijit Singh"], False, False, ("#be123c", "#4f46e5"),
        "Official 2027 Hyderabad stop of Arijit Singh's India Tour at Gachibowli Outdoor Stadium."
    ),
    (
        "Shreya Ghoshal – The Unstoppable India Tour (New Delhi)",
        "Music", "Bollywood / Hindi Live", "Hindi", "Indira Gandhi Arena",
        "2027-02-14 19:30:00", 3000, ["Shreya Ghoshal"], True, False, ("#9333ea", "#ec4899"),
        "Shreya Ghoshal live in New Delhi on her 2027 Unstoppable India Tour at Indira Gandhi Arena."
    ),
    (
        "Weverse Con Festival India 2027",
        "Festival", "K-pop / Global Festival", "Korean, English", "Yashobhoomi (IICC)",
        "2027-03-27 16:00:00", 2499, ["ENHYPEN", "TXT (TOMORROW X TOGETHER)", "LE SSERAFIM"], True, False, ("#2563eb", "#ec4899"),
        "HYBE's flagship Weverse Con Festival India debut at Yashobhoomi (IICC), New Delhi featuring K-pop and global acts."
    ),
    (
        "Lollapalooza India 2027",
        "Festival", "Multi-Artist Rock, Pop & Indie", "English, Hindi", "Mahalaxmi Race Course",
        "2027-01-23 14:00:00", 5999, ["Limp Bizkit & Global Acts", "Aria Menon"], True, False, ("#ea580c", "#db2777"),
        "Fifth edition of Lollapalooza India at Mahalaxmi Race Course, Mumbai across four stages."
    ),
    (
        "Foo Fighters – India Tour 2027 (Bengaluru)",
        "Music", "Rock & Alternative Rock", "English", "Bengaluru LIVE Grounds",
        "2027-01-29 19:00:00", 4500, ["Foo Fighters"], True, False, ("#dc2626", "#1e293b"),
        "Foo Fighters' historic first-ever India debut rock concert in Bengaluru."
    ),

    # Clearly Labelled [DEMO] Showcase Concerts across all remaining categories & priority cities
    (
        "Backwater Harmony Live [DEMO]",
        "Music", "Malayalam Live", "Malayalam", "Marine Arena",
        "2027-01-10 19:00:00", 900, ["Thaikkudam Pulse Collective"], True, True, ("#0284c7", "#0d9488"),
        "[DEMO SHOWCASE] Vibrant Malayalam fusion & contemporary live concert by Kochi's waterfront."
    ),
    (
        "Malabar Monsoon Beats [DEMO]",
        "Festival", "Regional Music Festival", "Malayalam", "Kozhikode Beach Amphitheatre",
        "2027-01-18 18:00:00", 750, ["Kozhikode Waves", "Thaikkudam Pulse Collective"], False, True, ("#0ea5e9", "#6366f1"),
        "[DEMO SHOWCASE] Open-air coastal regional music festival celebrating Malabar rhythms in Kozhikode."
    ),
    (
        "Marina Nights: Tamil Live [DEMO]",
        "Music", "Tamil Live", "Tamil", "Coromandel Open Arena",
        "2027-01-24 19:00:00", 1100, ["Kaveri Collective"], False, True, ("#f59e0b", "#dc2626"),
        "[DEMO SHOWCASE] High-energy Tamil live music evening featuring cinematic anthems and folk percussion."
    ),
    (
        "Deccan Melody Live [DEMO]",
        "Music", "Telugu Live", "Telugu", "HITEX Music Pavilion",
        "2027-02-06 19:00:00", 1000, ["Charminar Strings"], False, True, ("#7c3aed", "#06b6d4"),
        "[DEMO SHOWCASE] Celebratory Telugu concert bringing orchestral strings and rhythmic hits to Hyderabad."
    ),
    (
        "Namma Bengaluru Kannada Beats [DEMO]",
        "Music", "Kannada Live", "Kannada", "Skyline Auditorium",
        "2027-02-11 19:00:00", 850, ["Sahyadri Swara"], False, True, ("#eab308", "#dc2626"),
        "[DEMO SHOWCASE] Contemporary Kannada rock, folk, and melody showcase in Bengaluru."
    ),
    (
        "Raga Sunrise: Classical & Instrumental [DEMO]",
        "Music", "Classical & Instrumental", "Instrumental, Sanskrit", "Capital Hall",
        "2027-02-08 18:30:00", 800, ["Vidwan Raghavendra & Ensemble"], False, True, ("#b45309", "#7c2d12"),
        "[DEMO SHOWCASE] Intimate Indian classical veena, flute, and tabla jugalbandi in Thiruvananthapuram."
    ),
    (
        "Ananthapuri Acoustic Unplugged [DEMO]",
        "Music", "Acoustic & Unplugged", "Malayalam, English", "Capital Hall",
        "2027-02-22 19:00:00", 650, ["Nila Acoustic Project"], False, True, ("#10b981", "#0284c7"),
        "[DEMO SHOWCASE] Candlelit acoustic and unplugged indie performance in Thiruvananthapuram."
    ),
    (
        "Seoul Pop Spotlight [DEMO]",
        "Music", "K-pop / Korean Solo", "Korean, English", "Marine Arena",
        "2027-01-30 19:00:00", 2200, ["Minjae Park"], False, True, ("#ec4899", "#8b5cf6"),
        "[DEMO SHOWCASE] Korean solo pop showcase with choreographed stage lighting and live vocals."
    ),
    (
        "Starlight Arena: International Pop [DEMO]",
        "Music", "International Pop", "English", "Harbour Dome",
        "2027-02-26 20:00:00", 2800, ["Clara Vance"], True, True, ("#8b5cf6", "#ec4899"),
        "[DEMO SHOWCASE] International pop arena show featuring synth-pop hooks and full live band."
    ),
    (
        "Iron Riff: Alternative Rock Live [DEMO]",
        "Music", "Rock & Alternative Rock", "English", "Coromandel Open Arena",
        "2027-02-15 19:30:00", 1400, ["Voltage Horizon", "The Midnight Raagas"], False, True, ("#334155", "#ef4444"),
        "[DEMO SHOWCASE] Dual-headliner alternative rock and fusion guitar concert in Chennai."
    ),
    (
        "Sahyadri Indie Sessions [DEMO]",
        "Music", "Indie Music", "Hindi, English", "Koregaon Amphitheatre",
        "2027-02-19 19:00:00", 950, ["Paper Monsoon", "Aria Menon"], False, True, ("#0d9488", "#6d3df5"),
        "[DEMO SHOWCASE] Open-air indie singer-songwriter and dream-pop evening in Pune."
    ),
    (
        "Pulsewave Electronic Music Fest [DEMO]",
        "Festival", "EDM & Electronic", "English, Instrumental", "Mahalakshmi Lawns Pune",
        "2027-03-06 17:00:00", 1800, ["DJ Kairo", "DJ Aurex"], True, True, ("#06b6d4", "#6d3df5"),
        "[DEMO SHOWCASE] Full-scale EDM & progressive house festival with LED visuals in Pune."
    ),
    (
        "CYBERBEAT International DJ Night [DEMO]",
        "Music", "EDM & International DJ", "English", "Salt Lake Arena",
        "2027-02-28 20:00:00", 1600, ["DJ Aurex"], False, True, ("#2563eb", "#06b6d4"),
        "[DEMO SHOWCASE] High-octane international DJ and electronic bass showcase in Kolkata."
    ),
    (
        "Street Verse: Hip-Hop & Rap Live [DEMO]",
        "Music", "Hip-Hop & Rap", "Hindi, English", "Harbour Dome",
        "2027-03-02 20:00:00", 1200, ["MC Rudra & Rhyme Syndicate"], False, True, ("#111827", "#f59e0b"),
        "[DEMO SHOWCASE] Underground & mainstream bilingual hip-hop, cypher, and live beat showcase in Mumbai."
    ),
    (
        "Park Street Jazz & Blues [DEMO]",
        "Music", "Jazz & Blues", "English", "Park Street Heritage Hall",
        "2027-03-09 19:30:00", 1100, ["The Velvet Brass Quartet"], False, True, ("#78350f", "#d97706"),
        "[DEMO SHOWCASE] Classic brass, upright bass, and blues improvisation night in Kolkata."
    ),
    (
        "Mystic Strings: Sufi & Orchestra [DEMO]",
        "Music", "Sufi, Fusion & Orchestra", "Hindi, Urdu, Instrumental", "Siri Fort Auditorium",
        "2027-03-19 19:00:00", 1300, ["Sufi Sangam", "Royal Philharmonic Ensemble"], False, True, ("#4c1d95", "#be185d"),
        "[DEMO SHOWCASE] Grand fusion concert uniting Sufi qawwali vocals with a 20-piece symphony orchestra."
    ),
    (
        "Campus Echoes College Music Fest [DEMO]",
        "Festival", "College & Multi-Artist Festival", "Malayalam, Hindi, English", "Marine Arena",
        "2027-03-22 16:30:00", 600, ["Campus Collective", "Aria Menon", "The Midnight Raagas"], False, True, ("#16a34a", "#0284c7"),
        "[DEMO SHOWCASE] Multi-artist college music festival featuring student bands and headlining indie acts."
    ),
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _make_svg_poster(title: str, genre: str, city: str, c1: str, c2: str, is_demo: bool) -> str:
    os.makedirs(POSTER_DIR, exist_ok=True)
    fname = f"{_slug(title)}.svg"
    fpath = os.path.join(POSTER_DIR, fname)
    badge = "DEMO SHOWCASE" if is_demo else "VERIFIED 2027"
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 420" width="800" height="420">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{escape(c1)}"/>
      <stop offset="100%" stop-color="{escape(c2)}"/>
    </linearGradient>
  </defs>
  <rect width="800" height="420" fill="url(#g)"/>
  <circle cx="690" cy="80" r="140" fill="rgba(255,255,255,0.08)"/>
  <circle cx="110" cy="360" r="160" fill="rgba(255,255,255,0.06)"/>
  <rect x="36" y="32" width="160" height="32" rx="16" fill="rgba(0,0,0,0.35)"/>
  <text x="116" y="53" fill="#fff" font-family="system-ui,Segoe UI,sans-serif" font-size="13" font-weight="700" text-anchor="middle">{badge}</text>
  <text x="40" y="210" fill="#fff" font-family="system-ui,Segoe UI,sans-serif" font-size="32" font-weight="800">{escape(title[:42])}</text>
  <text x="40" y="255" fill="rgba(255,255,255,0.9)" font-family="system-ui,Segoe UI,sans-serif" font-size="20" font-weight="600">{escape(genre)}</text>
  <text x="40" y="360" fill="rgba(255,255,255,0.85)" font-family="system-ui,Segoe UI,sans-serif" font-size="18" font-weight="700">EVENTRA LIVE · {escape(city.upper())}</text>
</svg>'''
    with open(fpath, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return f"/uploads/posters/{fname}"


def run_concerts() -> int:
    org = User.query.filter_by(email="org@demo.com").first() or User.query.filter_by(role="organizer").first()
    if org:
        org.organizer_verified = True
    org_id = org.id if org else None

    venue_map = {}
    for name, city, addr, lat, lng, cap, fac in VENUES_DATA:
        v = Venue.query.filter_by(name=name, city=city).first()
        if not v:
            v = Venue(name=name, city=city, address=addr, latitude=lat, longitude=lng, capacity=cap, facilities=fac)
            db.session.add(v)
            db.session.flush()
        venue_map[name] = v

    artist_map = {a.name: a for a in Artist.query.all()}
    for name, genre, bio, songs in ARTISTS_DATA:
        if name not in artist_map:
            a = Artist(name=name, genre=genre, bio=bio, popular_songs=songs)
            db.session.add(a)
            db.session.flush()
            artist_map[name] = a

    added = 0
    for title, cat, genre, lang, vname, dt_str, price, art_names, tr, is_demo, pal, desc in CONCERTS_DATA:
        starts_at = datetime.fromisoformat(dt_str)
        existing = Event.query.filter_by(title=title, starts_at=starts_at).first()
        if existing:
            continue
        v = venue_map[vname]
        poster_url = _make_svg_poster(title, genre, v.city, pal[0], pal[1], is_demo)
        ev = Event(
            title=title,
            category=cat,
            genre=genre,
            language=lang,
            description=desc,
            poster_url=poster_url,
            city=v.city,
            starts_at=starts_at,
            base_price=price,
            capacity=80,
            trending=tr,
            approval_status="approved",
            is_demo=is_demo,
            venue_id=v.id,
            organizer_id=org_id,
        )
        ev.artists = [artist_map[n] for n in art_names if n in artist_map]
        db.session.add(ev)
        db.session.flush()

        # Configure all 5 advanced ticket tiers (80 seats: A=10 VIP, B=10 Platinum, C=10 Gold, D-E=20 Silver, F-H=30 General)
        tier_specs = [
            ("General", 1.0, 30, "F-H"),
            ("Silver", 1.3, 20, "D-E"),
            ("Gold", 1.8, 10, "C"),
            ("Platinum", 2.4, 10, "B"),
            ("VIP", 3.0, 10, "A"),
        ]
        for idx, (tname, mult, tcap, rrange) in enumerate(tier_specs):
            db.session.add(
                EventTicketTier(
                    event_id=ev.id,
                    name=tname,
                    price=round(float(price) * mult),
                    capacity=tcap,
                    row_range=rrange,
                    sort_order=idx,
                )
            )
        added += 1

    # Seed sample promotional coupons idempotently
    for code, dtype, val, min_amt, max_disc in [
        ("EVENTRA10", "percent", 10, 500, 1000),
        ("MUSIC250", "fixed", 250, 1500, None),
    ]:
        if not Coupon.query.filter_by(code=code).first():
            db.session.add(
                Coupon(
                    code=code,
                    discount_type=dtype,
                    value=val,
                    min_amount=min_amt,
                    max_discount=max_disc,
                    usage_limit=500,
                    per_user_limit=2,
                    expires_at=datetime.now() + timedelta(days=365),
                    active=True,
                )
            )

    db.session.commit()
    return added
