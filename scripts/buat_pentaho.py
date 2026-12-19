"""Membuat paket ETL Pentaho (6 transformation .ktr + 1 job .kjb) untuk DW hotel.

Hasil: folder etl_pentaho/. Jalankan: python scripts/buat_pentaho.py
Kalau file .ktr sudah diedit di Spoon, jangan jalankan skrip ini lagi karena file akan ditimpa.
"""
import os
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "etl_pentaho")
OLTP, DW = "conn_hotel_oltp", "conn_hotel_dw"

PARAMS = {
    "OLTP_DB": ("hotel_oltp", "Nama database sumber (OLTP)"),
    "DW_DB": ("hotel_dw", "Nama database data warehouse"),
}
TGL = {"TGL_EFEKTIF": ("", "Tanggal mulai berlaku versi baru SCD2 (yyyy-MM-dd). Kosong = hari ini")}


def tag(name, value=""):
    value = "" if value is None else str(value)
    return f"<{name}>{escape(value)}</{name}>" if value else f"<{name}/>"


def tags(**kw):
    return "".join(tag(k, v) for k, v in kw.items())


def params_xml(params):
    return "<parameters>" + "".join(
        "<parameter>" + tags(name=n, default_value=d, description=k) + "</parameter>"
        for n, (d, k) in params.items()) + "</parameters>"


def connection(name, db):
    attrs = {"PORT_NUMBER": "5432", "SUPPORTS_BOOLEAN_DATA_TYPE": "Y", "SUPPORTS_TIMESTAMP_DATA_TYPE": "Y",
             "PRESERVE_RESERVED_WORD_CASE": "Y", "QUOTE_ALL_FIELDS": "N", "USE_POOLING": "N", "IS_CLUSTERED": "N"}
    return ("<connection>" + tags(name=name, server="localhost", type="POSTGRESQL", access="Native", database=db,
                                  port="5432", username="postgres", password="", servername="",
                                  data_tablespace="", index_tablespace="")
            + "<attributes>" + "".join("<attribute>" + tags(code=c, attribute=a) + "</attribute>"
                                        for c, a in attrs.items()) + "</attributes></connection>")


class Trans:
    def __init__(self, name, desc, params=PARAMS):
        self.name, self.desc, self.params = name, desc, params
        self.steps, self.hops, self.notes = [], [], []

    def step(self, name, typ, x, y, xml="", after=None):
        """Tambah step; `after` = nama step (atau daftar) sebelum step ini."""
        self.steps.append((name, typ, x, y, xml))
        for a in ([after] if isinstance(after, str) else after or []):
            self.hops.append((a, name))
        return name

    def note(self, text, x, y, w=420):
        self.notes.append((text, x, y, w, 26 + 16 * text.count("\n")))

    # ---- step siap pakai -------------------------------------------------
    def table_input(self, name, x, y, conn, sql):
        return self.step(name, "TableInput", x, y, tags(
            connection=conn, sql=sql, limit=0, lookup="", execute_each_row="N", variables_active="Y",
            lazy_conversion_active="N", cached_row_meta_active="N"))

    def lookup(self, name, x, y, after, table, keys, values, conn=DW, schema="dw", cache=True):
        """keys: (field tabel, kondisi, field stream); values: (field tabel, nama baru, tipe)."""
        c = "Y" if cache else "N"
        xml = tags(connection=conn, cache=c, cache_load_all=c, cache_size=0) + "<lookup>" + tags(
            schema=schema, table=table, orderby="", fail_on_multiple="N", eat_row_on_failure="N")
        xml += "".join("<key>" + tags(name=s, field=f, condition=o, name2="") + "</key>" for f, o, s in keys)
        xml += "".join("<value>" + tags(name=f, rename=r, default="", type=t) + "</value>" for f, r, t in values)
        return self.step(name, "DBLookup", x, y, xml + "</lookup>", after)

    def table_output(self, name, x, y, after, table, fields, schema="dw", truncate="N"):
        xml = tags(connection=DW, schema=schema, table=table, commit=1000, truncate=truncate, ignore_errors="N",
                   use_batch="Y", specify_fields="Y", partitioning_enabled="N", partitioning_field="",
                   partitioning_daily="N", partitioning_monthly="Y", tablename_in_field="N", tablename_field="",
                   tablename_in_table="Y", return_keys="N", return_field="")
        xml += "<fields>" + "".join("<field>" + tags(column_name=c, stream_name=s) + "</field>"
                                    for c, s in pairs(fields)) + "</fields>"
        return self.step(name, "TableOutput", x, y, xml, after)

    def update(self, name, x, y, after, table, keys, fields, commit=100):
        xml = tags(connection=DW, skip_lookup="N", commit=commit, use_batch="N", error_ignored="N",
                   ignore_flag_field="") + "<lookup>" + tags(schema="dw", table=table)
        xml += "".join("<key>" + tags(name=s, field=f, condition="=", name2="") + "</key>" for f, s in pairs(keys))
        xml += "".join("<value>" + tags(name=f, rename=s) + "</value>" for f, s in pairs(fields))
        return self.step(name, "Update", x, y, xml + "</lookup>", after)

    def insert_update(self, name, x, y, after, table, keys, fields, upd="Y"):
        """upd: 'Y' semua kolom di-update, 'N' hanya insert, atau set nama kolom yang boleh berubah."""
        def u(f):
            return ("Y" if f in upd else "N") if isinstance(upd, set) else upd
        xml = tags(connection=DW, commit=1000, update_bypassed="Y" if upd == "N" else "N") + "<lookup>"
        xml += tags(schema="dw", table=table)
        xml += "".join("<key>" + tags(name=s, field=f, condition="=", name2="") + "</key>" for f, s in pairs(keys))
        xml += "".join("<value>" + tags(name=f, rename=s, update=u(f)) + "</value>" for f, s in pairs(fields))
        return self.step(name, "InsertUpdate", x, y, xml + "</lookup>", after)

    def filter(self, name, x, y, after, left, op, right="", const=None, yes="", no=""):
        cond = tags(negated="N", leftvalue=left, function=op, rightvalue=right)
        if const is not None:
            typ = "Integer" if isinstance(const, int) else "String"
            cond += "<value>" + tags(name="constant", type=typ, text=const, length=-1,
                                     precision=0 if typ == "Integer" else -1, isnull="N",
                                     mask="####0;-####0" if typ == "Integer" else "") + "</value>"
        self.step(name, "FilterRows", x, y, tags(send_true_to=yes, send_false_to=no)
                  + "<compare><condition>" + cond + "</condition></compare>", after)
        return name

    def calc(self, name, x, y, after, rows):
        """rows: (field baru, jenis, A, B, C, tipe)."""
        xml = tag("failIfNoFile", "N") + "".join("<calculation>" + tags(
            field_name=n, calc_type=t, field_a=a, field_b=b, field_c=c, value_type=v, value_length=-1,
            value_precision=-1, remove="N", conversion_mask="", decimal_symbol="", grouping_symbol="",
            currency_symbol="") + "</calculation>" for n, t, a, b, c, v in rows)
        return self.step(name, "Calculator", x, y, xml, after)

    def java(self, name, x, y, after, rows):
        """User Defined Java Expression. rows: (field baru, ekspresi, tipe)."""
        xml = "".join("<formula>" + tags(field_name=n, formula_string=e, value_type=t, value_length=-1,
                                         value_precision=-1, replace_field="") + "</formula>" for n, e, t in rows)
        return self.step(name, "Janino", x, y, xml, after)

    def now(self, name, x, y, after, field):
        return self.step(name, "SystemInfo", x, y, "<fields><field>" + tags(
            name=field, type="system date (fixed)") + "</field></fields>", after)

    def group(self, name, x, y, after, keys, aggs):
        xml = tag("give_back_row", "N") + "<group>" + "".join(
            "<field>" + tag("name", k) + "</field>" for k in keys) + "</group><fields>"
        xml += "".join("<field>" + tags(aggregate=n, subject=s, type=t, valuefield="") + "</field>"
                       for n, s, t in aggs)
        return self.step(name, "MemoryGroupBy", x, y, xml + "</fields>", after)

    def stream_lookup(self, name, x, y, after, source, keys, values):
        xml = tags(**{"from": source}, input_sorted="N", preserve_memory="Y", sorted_list="N", integer_pair="N")
        xml += "<lookup>" + "".join("<key>" + tags(name=s, field=f) + "</key>" for s, f in keys)
        xml += "".join("<value>" + tags(name=f, rename=r, default="0", type=t) + "</value>" for f, r, t in values)
        return self.step(name, "StreamLookup", x, y, xml + "</lookup>", [after, source])

    def dummy(self, name, x, y, after):
        return self.step(name, "Dummy", x, y, "", after)

    # ---- simpan ----------------------------------------------------------
    def save(self):
        s = '<?xml version="1.0" encoding="UTF-8"?>\n<transformation><info>'
        s += tags(name=self.name, description=self.desc, extended_description="Final Project BI - Kelompok 2 (Hotel)",
                  trans_version="", trans_type="Normal", trans_status=0, directory="/")
        s += params_xml(self.params)
        s += tags(size_rowset=10000, sleep_time_empty=50, sleep_time_full=50, unique_connections="N",
                  feedback_shown="Y", feedback_size=50000, using_thread_priorities="Y")
        s += "</info><notepads>"
        for t, x, y, w, h in self.notes:
            s += "<notepad>" + tags(note=t, xloc=x, yloc=y, width=w, heigth=h, fontname="Segoe UI", fontsize=9,
                                    fontbold="N", fontitalic="N", fontcolorred=0, fontcolorgreen=0, fontcolorblue=0,
                                    backgroundcolorred=255, backgroundcolorgreen=242, backgroundcolorblue=204,
                                    bordercolorred=200, bordercolorgreen=160, bordercolorblue=60) + "</notepad>"
        s += "</notepads>" + connection(OLTP, "${OLTP_DB}") + connection(DW, "${DW_DB}") + "<order>"
        s += "".join("<hop>" + tags(**{"from": a}, to=b, enabled="Y") + "</hop>" for a, b in self.hops) + "</order>"
        for n, t, x, y, xml in self.steps:
            # distribute N = baris disalin ke semua cabang (dipakai step yang punya lebih dari satu keluaran)
            copy = sum(h[0] == n for h in self.hops) > 1 and t != "FilterRows"
            s += "\n<step>" + tags(name=n, type=t, description="", distribute="N" if copy else "Y", custom_distribution="", copies=1)
            s += "<partitioning><method>none</method><schema_name/></partitioning>" + xml
            s += f"<GUI><xloc>{x}</xloc><yloc>{y}</yloc><draw>Y</draw></GUI></step>"
        s += "\n</transformation>\n"
        with open(os.path.join(OUT, self.name + ".ktr"), "w", encoding="utf-8", newline="\n") as f:
            f.write(s)


def pairs(fields):
    """'nama' atau ('kolom tabel', 'field stream') -> pasangan."""
    return [(f, f) if isinstance(f, str) else f for f in fields]


def date_key(field):
    return (f'{field} == null ? null : Long.valueOf(new java.text.SimpleDateFormat("yyyyMMdd").format({field}))')


# =========================================================================
# P1: extract booking ke staging + dimensi umum
# =========================================================================
t = Trans("P1_extract_dan_dimensi_umum", "Extract booking OLTP ke staging dan load dimensi umum")
t.note("EXTRACT: booking OLTP -> stg.booking, ditambah kolom turunan", 40, 20)
a = t.table_input("Booking OLTP", 80, 90, OLTP, """SELECT booking_id, hotel_id, booking_date, arrival_date, lead_time,
       stays_weekend_nights AS weekend_nights, stays_week_nights AS week_nights,
       adults, children, babies, meal_code, country_code, segment_id, channel_id,
       is_repeated_guest, reserved_room_type, assigned_room_type, booking_changes,
       deposit_type_id, agent_id, days_in_waiting_list, customer_type_id, adr,
       required_car_parking_spaces AS parking_spaces,
       total_of_special_requests AS special_requests,
       reservation_status, reservation_status_date AS status_date
FROM booking
ORDER BY booking_id""")
a = t.calc("Hitung malam dan tamu", 300, 90, a, [
    ("total_nights", "ADD", "weekend_nights", "week_nights", "", "Integer"),
    ("total_guests", "ADD3", "adults", "children", "babies", "Integer"),
    ("departure_date", "ADD_DAYS", "arrival_date", "total_nights", "", "Date")])
STG = ["booking_id", "hotel_id", "booking_date", "arrival_date", "departure_date", "lead_time", "weekend_nights",
       "week_nights", "total_nights", "adults", "children", "babies", "total_guests", "meal_code", "country_code",
       "segment_id", "channel_id", "is_repeated_guest", "reserved_room_type", "assigned_room_type",
       "booking_changes", "deposit_type_id", "agent_id", "days_in_waiting_list", "customer_type_id", "adr",
       "parking_spaces", "special_requests", "reservation_status", "status_date"]
t.table_output("stg.booking (truncate)", 540, 90, a, "booking", STG, schema="stg", truncate="Y")

t.note("dim_date: kalender 2013-2017", 40, 150)
a = t.step("Generate rows", "RowGenerator", 80, 220, "<fields><field>" + tags(
    name="tanggal_awal", type="Date", format="yyyy-MM-dd", currency="", decimal="", group="", nullif="2013-01-01",
    length=-1, precision=-1, set_empty_string="N") + "</field></fields>" + tags(
    limit=1826, never_ending="N", interval_in_ms=5000, row_time_field="now", last_time_field="FiveSecondsAgo"))
a = t.step("Add sequence", "Sequence", 240, 220, tags(
    valuename="hari_ke", use_database="N", connection="", schema="", seqname="SEQ_", use_counter="Y",
    counter_name="", start_at=0, increment_by=1, max_value=999999999), a)
a = t.calc("Atribut tanggal", 400, 220, a, [
    ("full_date", "ADD_DAYS", "tanggal_awal", "hari_ke", "", "Date"),
    ("day_of_month", "DAY_OF_MONTH", "full_date", "", "", "Integer"),
    ("month_num", "MONTH_OF_DATE", "full_date", "", "", "Integer"),
    ("year", "YEAR_OF_DATE", "full_date", "", "", "Integer"),
    ("week_of_year", "WEEK_OF_YEAR_ISO8601", "full_date", "", "", "Integer")])


def fmt(mask):
    return f'new java.text.SimpleDateFormat("{mask}", java.util.Locale.ENGLISH).format(full_date)'


a = t.java("Nama hari dan bulan", 580, 220, a, [
    ("date_key", f'Long.valueOf({fmt("yyyyMMdd")})', "Integer"),
    ("day_name", fmt("EEEE"), "String"),
    ("day_of_week", f'Long.valueOf({fmt("u")})', "Integer"),
    ("is_weekend", f'Boolean.valueOf(Integer.parseInt({fmt("u")}) >= 6)', "Boolean"),
    ("month_name", fmt("MMMM"), "String"), ("month_short", fmt("MMM"), "String"),
    ("year_month", fmt("yyyy-MM"), "String"),
    ("quarter", f'"Q" + ((Integer.parseInt({fmt("M")}) + 2) / 3)', "String")])
t.insert_update("dim_date (insert baru)", 780, 220, a, "dim_date", ["date_key"],
                ["date_key", "full_date", "day_of_month", "day_name", "day_of_week", "is_weekend", "week_of_year",
                 "month_num", "month_name", "month_short", "year_month", "quarter", "year"], upd="N")

t.note("dim_hotel: hotel_name SCD Type 1 (ditimpa), hotel_type dan location SCD Type 0 (update = N)", 40, 280, 560)
a = t.table_input("Hotel OLTP", 80, 350, OLTP, "SELECT hotel_id, hotel_name, hotel_type, location\nFROM hotel ORDER BY hotel_id")
t.insert_update("dim_hotel", 300, 350, a, "dim_hotel", ["hotel_id"],
                ["hotel_id", "hotel_name", "hotel_type", "location"], upd={"hotel_name"})

t.note("Dimensi lookup kecil (SCD Type 1)", 40, 410)
for i, (src, dim, key, col) in enumerate([
        ("room_type", "dim_room_type", "room_type_code", "description"),
        ("market_segment", "dim_market_segment", "segment_id", "segment_name"),
        ("distribution_channel", "dim_distribution_channel", "channel_id", "channel_name")]):
    y = 480 + i * 80
    a = t.table_input(f"{src} OLTP", 80, y, OLTP, f"SELECT {key}, {col}\nFROM {src} ORDER BY {key}")
    t.insert_update(dim, 300, y, a, dim, [key], [key, col], upd={col})

t.note("dim_booking_profile: junk dimension, kombinasi atribut yang muncul di booking", 520, 410, 480)
a = t.table_input("Kombinasi profil OLTP", 560, 480, OLTP, """SELECT DISTINCT b.meal_code, m.meal_name, d.deposit_name AS deposit_type,
       c.customer_type_name AS customer_type,
       CASE WHEN b.is_repeated_guest THEN 'Repeat' ELSE 'New' END AS guest_status
FROM booking b
JOIN meal_plan m     ON m.meal_code = b.meal_code
JOIN deposit_type d  ON d.deposit_type_id = b.deposit_type_id
JOIN customer_type c ON c.customer_type_id = b.customer_type_id
ORDER BY 1, 3, 4, 5""")
PROF = ["meal_code", "deposit_type", "customer_type", "guest_status"]
t.insert_update("dim_booking_profile", 780, 480, a, "dim_booking_profile", PROF, PROF + ["meal_name"], upd="N")
t.save()

# =========================================================================
# P2: dim_country (SCD 0 + 1)
# =========================================================================
t = Trans("P2_dim_country", "dim_country: SCD Type 0 (country_code, continent) dan Type 1 (country_name)")
t.note("SCD Type 1: country_name ditimpa tanpa riwayat.\nSCD Type 0: continent tidak ikut di-update walau sumber berubah.",
       60, 20, 480)
a = t.table_input("Country OLTP", 80, 200, OLTP, "SELECT country_code, country_name, continent\nFROM country ORDER BY country_code")
a = t.lookup("Cari di dim_country", 260, 200, a, "dim_country", [("country_code", "=", "country_code")],
             [("country_key", "country_key", "Integer"), ("country_name", "nama_lama", "String")], cache=False)
t.filter("Negara baru?", 440, 200, a, "country_key", "IS NULL", yes="Insert negara baru", no="Nama berubah?")
t.table_output("Insert negara baru", 620, 100, "Negara baru?", "dim_country",
               ["country_code", "country_name", "continent"])
t.filter("Nama berubah?", 620, 280, "Negara baru?", "country_name", "<>", "nama_lama",
         yes="Waktu update", no="Tidak berubah")
t.now("Waktu update", 800, 200, "Nama berubah?", "waktu_update")
t.update("Update nama (SCD1)", 980, 200, "Waktu update", "dim_country", ["country_key"],
         ["country_name", ("updated_at", "waktu_update")])
t.dummy("Tidak berubah", 800, 340, "Nama berubah?")
t.save()

# =========================================================================
# P3: dim_agent (SCD 2 + 1)
# =========================================================================
t = Trans("P3_dim_agent", "dim_agent: SCD Type 2 (agent_tier) dan Type 1 (agent_name)", {**PARAMS, **TGL})
t.note("SCD Type 2: kalau agent_tier berubah, versi lama ditutup (valid_to, is_current = false)\n"
       "lalu versi baru disisipkan mulai TGL_EFEKTIF.", 60, 20, 560)
a = t.table_input("Agent OLTP", 80, 220, OLTP, """SELECT agent_id, agent_name, agent_tier,
       COALESCE(NULLIF('${TGL_EFEKTIF}', ''), CURRENT_DATE::text)::date     AS tgl_mulai,
       COALESCE(NULLIF('${TGL_EFEKTIF}', ''), CURRENT_DATE::text)::date - 1 AS tgl_tutup,
       TRUE AS nilai_true, FALSE AS nilai_false
FROM agent
ORDER BY agent_id""")
a = t.lookup("Cari versi aktif", 240, 220, a, "dim_agent",
             [("agent_id", "=", "agent_id"), ("is_current", "=", "nilai_true")],
             [("agent_key", "agent_key", "Integer"), ("agent_name", "nama_lama", "String"),
              ("agent_tier", "tier_lama", "String")], cache=False)
t.filter("Agen baru?", 400, 220, a, "agent_key", "IS NULL", yes="Insert agen baru", no="Nama berubah?")
VER = ["agent_id", "agent_name", "agent_tier", ("valid_from", "tgl_mulai")]
t.table_output("Insert agen baru", 580, 120, "Agen baru?", "dim_agent", VER)
t.filter("Nama berubah?", 580, 300, "Agen baru?", "agent_name", "<>", "nama_lama",
         yes="Update nama (SCD1)", no="Tier berubah?")
t.update("Update nama (SCD1)", 580, 420, "Nama berubah?", "dim_agent", ["agent_id"], ["agent_name"], commit=1)
t.filter("Tier berubah?", 760, 300, ["Nama berubah?", "Update nama (SCD1)"], "agent_tier", "<>", "tier_lama",
         yes="Tutup versi lama (SCD2)", no="Tidak berubah")
t.update("Tutup versi lama (SCD2)", 940, 220, "Tier berubah?", "dim_agent", ["agent_key"],
         [("valid_to", "tgl_tutup"), ("is_current", "nilai_false")])
t.table_output("Insert versi baru (SCD2)", 1140, 220, "Tutup versi lama (SCD2)", "dim_agent", VER)
t.dummy("Tidak berubah", 940, 400, "Tier berubah?")
t.note("Baris khusus untuk booking tanpa agen", 60, 480, 300)
a = t.table_input("Baris No Agent", 80, 550, DW, "SELECT 0 AS agent_id, 'No Agent' AS agent_name, 'N/A' AS agent_tier,\n"
                  "       DATE '1900-01-01' AS valid_from")
t.insert_update("No Agent (sekali saja)", 280, 550, a, "dim_agent", ["agent_id"],
                ["agent_id", "agent_name", "agent_tier", "valid_from"], upd="N")
t.save()

# =========================================================================
# P4: fact_booking (transactional)
# =========================================================================
KEY_AGENT = [("agent_id", "=", "agent_nk"), ("valid_from", "<=", "booking_date"), ("valid_to", ">=", "booking_date")]
t = Trans("P4_fact_booking", "fact_booking: transactional fact, 1 baris = 1 booking")
t.note("Transactional fact: hanya booking baru yang disisipkan, transaksi lama tidak diubah.\n"
       "Lookup dim_agent memakai tanggal booking supaya mengenai versi SCD2 yang benar.", 60, 20, 560)
a = t.table_input("Booking staging", 80, 140, DW, "SELECT s.*, COALESCE(s.agent_id, 0) AS agent_nk\nFROM stg.booking s\nORDER BY booking_id")
a = t.lookup("Sudah ada di fact?", 240, 140, a, "fact_booking", [("booking_id", "=", "booking_id")],
             [("booking_id", "booking_ada", "Integer")])
t.filter("Booking baru?", 400, 140, a, "booking_ada", "IS NULL", yes="Hitung ukuran", no="Lewati")
t.dummy("Lewati", 400, 260, "Booking baru?")
a = t.java("Hitung ukuran", 580, 140, "Booking baru?", [
    ("booking_date_key", date_key("booking_date"), "Integer"),
    ("arrival_date_key", date_key("arrival_date"), "Integer"),
    ("room_revenue", '"Check-Out".equals(reservation_status) ? Double.valueOf(adr.doubleValue() * total_nights.longValue()) : Double.valueOf(0)', "Number"),
    ("is_canceled", '"Check-Out".equals(reservation_status) ? Long.valueOf(0) : Long.valueOf(1)', "Integer"),
    ("is_room_changed", "reserved_room_type.equals(assigned_room_type) ? Long.valueOf(0) : Long.valueOf(1)", "Integer"),
    ("guest_status", 'is_repeated_guest.booleanValue() ? "Repeat" : "New"', "String")])
LOOK = [
    ("Lookup dim_hotel", "dim_hotel", [("hotel_id", "=", "hotel_id")], ("hotel_key", "hotel_key")),
    ("Lookup dim_country", "dim_country", [("country_code", "=", "country_code")], ("country_key", "country_key")),
    ("Lookup dim_agent (SCD2)", "dim_agent", KEY_AGENT, ("agent_key", "agent_key")),
    ("Lookup dim_market_segment", "dim_market_segment", [("segment_id", "=", "segment_id")], ("segment_key", "segment_key")),
    ("Lookup dim_distribution_channel", "dim_distribution_channel", [("channel_id", "=", "channel_id")], ("channel_key", "channel_key")),
    ("Lookup kamar dipesan", "dim_room_type", [("room_type_code", "=", "reserved_room_type")], ("room_type_key", "reserved_room_key")),
    ("Lookup kamar diberikan", "dim_room_type", [("room_type_code", "=", "assigned_room_type")], ("room_type_key", "assigned_room_key")),
]
spots = [(800, 140), (1000, 140), (1000, 280), (800, 280), (580, 280), (580, 420), (800, 420)]
for (n, tbl, keys, (f, r)), (x, y) in zip(LOOK, spots):
    a = t.lookup(n, x, y, a, tbl, keys, [(f, r, "Integer")])
a = t.lookup("Nama deposit (OLTP)", 1000, 420, a, "deposit_type", [("deposit_type_id", "=", "deposit_type_id")],
             [("deposit_name", "deposit_type", "String")], conn=OLTP, schema="public")
a = t.lookup("Nama tipe pelanggan (OLTP)", 1000, 560, a, "customer_type",
             [("customer_type_id", "=", "customer_type_id")],
             [("customer_type_name", "customer_type", "String")], conn=OLTP, schema="public")
a = t.lookup("Lookup dim_booking_profile", 800, 560, a, "dim_booking_profile", [(c, "=", c) for c in PROF],
             [("profile_key", "profile_key", "Integer")])
t.table_output("Insert fact_booking", 580, 560, a, "fact_booking", [
    "booking_id", "booking_date_key", "arrival_date_key", "hotel_key", "country_key", "agent_key", "segment_key",
    "channel_key", "reserved_room_key", "assigned_room_key", "profile_key", "lead_time", "weekend_nights",
    "week_nights", "total_nights", "adults", "children", "babies", "total_guests", "adr", "room_revenue",
    "is_canceled", "is_room_changed", "booking_changes", "special_requests", "parking_spaces",
    "days_in_waiting_list"])
t.save()

# =========================================================================
# P5: fact_daily_occupancy (periodic snapshot)
# =========================================================================
t = Trans("P5_fact_daily_occupancy", "fact_daily_occupancy: periodic snapshot, 1 baris = 1 hotel per hari")
t.note("Periodic snapshot: setiap hotel punya satu baris untuk setiap hari.\n"
       "Booking Check-Out digandakan per malam menginap (Clone row), lalu dijumlahkan per hari.", 60, 20, 560)
src = t.table_input("Booking staging", 80, 320, DW, """SELECT hotel_id, booking_date, arrival_date, departure_date, total_nights,
       total_nights - 1 AS jumlah_clone, total_guests, adr, reservation_status, status_date
FROM stg.booking""")
g5 = t.group("Booking baru per hari", 700, 140, src, ["hotel_id", "booking_date"], [("n_baru", "hotel_id", "COUNT_ANY")])
t.filter("Dibatalkan?", 260, 230, src, "reservation_status", "=", const="Canceled", yes="Pembatalan per hari")
g4 = t.group("Pembatalan per hari", 700, 230, "Dibatalkan?", ["hotel_id", "status_date"], [("n_batal", "hotel_id", "COUNT_ANY")])
t.filter("Check-Out?", 260, 410, src, "reservation_status", "=", const="Check-Out", yes="Tamu menginap")
ci = t.dummy("Tamu menginap", 400, 410, "Check-Out?")
g2 = t.group("Kedatangan per hari", 700, 320, ci, ["hotel_id", "arrival_date"], [("n_datang", "hotel_id", "COUNT_ANY")])
g3 = t.group("Kepulangan per hari", 700, 410, ci, ["hotel_id", "departure_date"], [("n_pulang", "hotel_id", "COUNT_ANY")])
t.filter("Menginap >= 1 malam?", 400, 520, ci, "total_nights", ">", const=0, yes="Clone per malam")
a = t.step("Clone per malam", "CloneRow", 540, 520, tags(
    nrclones=0, addcloneflag="N", cloneflagfield="", nrcloneinfield="Y", nrclonefield="jumlah_clone",
    addclonenum="Y", clonenumfield="malam_ke"), "Menginap >= 1 malam?")
a = t.calc("Tanggal malam", 540, 620, a, [("tgl_malam", "ADD_DAYS", "arrival_date", "malam_ke", "", "Date")])
g1 = t.group("Hunian per hari", 700, 520, a, ["hotel_id", "tgl_malam"], [
    ("n_kamar", "hotel_id", "COUNT_ANY"), ("n_tamu", "total_guests", "SUM"), ("n_revenue", "adr", "SUM")])
a = t.table_input("Kalender x hotel", 700, 720, DW, """SELECT d.date_key, d.full_date, h.hotel_key, h.hotel_id
FROM dw.dim_date d
CROSS JOIN dw.dim_hotel h
WHERE d.full_date BETWEEN (SELECT MIN(arrival_date) FROM stg.booking)
                      AND (SELECT MAX(arrival_date) FROM stg.booking)
ORDER BY d.date_key, h.hotel_key""")
for n, g, dcol, vals, y in [
        ("Ambil hunian", g1, "tgl_malam", [("n_kamar", "rooms_occupied", "Integer"), ("n_tamu", "guests_in_house", "Integer"),
                                           ("n_revenue", "room_revenue", "Number")], 620),
        ("Ambil kepulangan", g3, "departure_date", [("n_pulang", "departures", "Integer")], 500),
        ("Ambil kedatangan", g2, "arrival_date", [("n_datang", "arrivals", "Integer")], 380),
        ("Ambil pembatalan", g4, "status_date", [("n_batal", "cancellations", "Integer")], 260),
        ("Ambil booking baru", g5, "booking_date", [("n_baru", "new_bookings", "Integer")], 140)]:
    a = t.stream_lookup(n, 940, y, a, g, [("hotel_id", "hotel_id"), ("full_date", dcol)], vals)
a = t.now("Waktu load", 1120, 140, a, "loaded_at")
t.insert_update("Simpan fact_daily_occupancy", 1120, 280, a, "fact_daily_occupancy", ["date_key", "hotel_key"],
                ["date_key", "hotel_key", "rooms_occupied", "guests_in_house", "room_revenue", "arrivals",
                 "departures", "new_bookings", "cancellations", "loaded_at"],
                upd={"rooms_occupied", "guests_in_house", "room_revenue", "arrivals", "departures", "new_bookings",
                     "cancellations", "loaded_at"})
t.save()

# =========================================================================
# P6: fact_booking_lifecycle (accumulating snapshot)
# =========================================================================
t = Trans("P6_fact_booking_lifecycle", "fact_booking_lifecycle: accumulating snapshot, 1 baris = siklus 1 booking")
t.note("Accumulating snapshot: booking baru disisipkan; kalau statusnya berubah,\n"
       "baris yang sama di-update dengan tanggal milestone yang baru tercapai.", 60, 20, 520)
a = t.table_input("Booking staging", 80, 140, DW, """SELECT booking_id, hotel_id, segment_id, COALESCE(agent_id, 0) AS agent_nk, booking_date,
       arrival_date, lead_time, reservation_status, status_date
FROM stg.booking
ORDER BY booking_id""")
a = t.java("Tanggal milestone", 260, 140, a, [
    ("cancel_date", '"Canceled".equals(reservation_status) ? status_date : null', "Date"),
    ("checkin_date", '"Check-Out".equals(reservation_status) ? arrival_date : null', "Date"),
    ("checkout_date", '"Check-Out".equals(reservation_status) ? status_date : null', "Date"),
    ("is_canceled", '"Canceled".equals(reservation_status) ? Long.valueOf(1) : Long.valueOf(0)', "Integer"),
    ("is_no_show", '"No-Show".equals(reservation_status) ? Long.valueOf(1) : Long.valueOf(0)', "Integer"),
    ("is_completed", '"Check-Out".equals(reservation_status) ? Long.valueOf(1) : Long.valueOf(0)', "Integer")])
a = t.calc("Selisih hari", 440, 140, a, [
    ("days_booking_to_cancel", "DATE_DIFF", "cancel_date", "booking_date", "", "Integer"),
    ("days_cancel_before_arrival", "DATE_DIFF", "arrival_date", "cancel_date", "", "Integer"),
    ("nights_stayed", "DATE_DIFF", "checkout_date", "checkin_date", "", "Integer")])
a = t.java("Date key", 620, 140, a, [(f"{c}_date_key", date_key(f"{c}_date"), "Integer")
                                     for c in ("booking", "arrival", "cancel", "checkin", "checkout")])
a = t.lookup("Lookup dim_hotel", 800, 140, a, "dim_hotel", [("hotel_id", "=", "hotel_id")], [("hotel_key", "hotel_key", "Integer")])
a = t.lookup("Lookup dim_agent (SCD2)", 1000, 140, a, "dim_agent", KEY_AGENT, [("agent_key", "agent_key", "Integer")])
a = t.lookup("Lookup dim_market_segment", 1000, 280, a, "dim_market_segment", [("segment_id", "=", "segment_id")],
             [("segment_key", "segment_key", "Integer")])
a = t.lookup("Cari di fact lifecycle", 800, 280, a, "fact_booking_lifecycle", [("booking_id", "=", "booking_id")],
             [("current_status", "status_lama", "String")])
t.filter("Booking baru?", 620, 280, a, "status_lama", "IS NULL", yes="Insert siklus baru", no="Status berubah?")
MILE = ["cancel_date_key", "checkin_date_key", "checkout_date_key", ("current_status", "reservation_status"),
        "days_booking_to_cancel", "days_cancel_before_arrival", "nights_stayed", "is_canceled", "is_no_show",
        "is_completed"]
t.table_output("Insert siklus baru", 620, 420, "Booking baru?", "fact_booking_lifecycle",
               ["booking_id", "hotel_key", "agent_key", "segment_key", "booking_date_key", "arrival_date_key",
                ("days_booking_to_arrival", "lead_time")] + MILE)
t.filter("Status berubah?", 440, 280, "Booking baru?", "reservation_status", "<>", "status_lama",
         yes="Waktu update", no="Tidak berubah")
t.now("Waktu update", 260, 280, "Status berubah?", "waktu_update")
t.update("Update milestone", 80, 280, "Waktu update", "fact_booking_lifecycle", ["booking_id"],
         MILE + [("last_updated_at", "waktu_update")], commit=1000)
t.dummy("Tidak berubah", 440, 420, "Status berubah?")
t.save()

# =========================================================================
# Job utama
# =========================================================================
URUT = ["P1_extract_dan_dimensi_umum", "P2_dim_country", "P3_dim_agent", "P4_fact_booking",
        "P5_fact_daily_occupancy", "P6_fact_booking_lifecycle"]


def entry(name, typ, x, y, xml=""):
    return ("\n<entry>" + tags(name=name, description="", type=typ) + xml
            + tags(parallel="N", draw="Y", nr=0, xloc=x, yloc=y) + "</entry>")


def hop(a, b, ok="Y", uncond="N"):
    return "<hop>" + tags(**{"from": a}, to=b, from_nr=0, to_nr=0, enabled="Y", evaluation=ok,
                          unconditional=uncond) + "</hop>"


s = '<?xml version="1.0" encoding="UTF-8"?>\n<job>' + tags(
    name="Job_ETL_Hotel", description="Menjalankan seluruh paket ETL DW hotel berurutan",
    extended_description="Final Project BI - Kelompok 2 (Hotel)", job_version="", job_status=0, directory="/")
s += params_xml({**PARAMS, **TGL}) + tags(pass_batchid="N", shared_objects_file="") + "<entries>"
s += entry("Start", "SPECIAL", 80, 160, tags(start="Y", dummy="N", repeat="N", schedulerType=0, intervalSeconds=0,
                                              intervalMinutes=60, hour=12, minutes=0, weekDay=1, DayOfMonth=1))
pos = [(280, 160), (540, 160), (800, 160), (800, 440), (540, 440), (280, 440)]
hops, prev = "", "Start"
for p, (x, y) in zip(URUT, pos):
    s += entry(p, "TRANS", x, y, tags(
        specification_method="filename", trans_object_id="", filename="${Internal.Entry.Current.Directory}/" + p + ".ktr",
        transname="", arg_from_previous="N", params_from_previous="N", exec_per_row="N", clear_rows="N",
        clear_files="N", set_logfile="N", logfile="", logext="", add_date="N", add_time="N", loglevel="Basic",
        cluster="N", slave_server_name="", set_append_logfile="N", wait_until_finished="Y",
        follow_abort_remote="N", create_parent_folder="N", logging_remote_work="N", run_configuration="Pentaho local")
        + "<parameters><pass_all_parameters>Y</pass_all_parameters></parameters>")
    hops += hop(prev, p, uncond="Y" if prev == "Start" else "N")
    hops += hop(p, "ETL gagal", ok="N")
    prev = p
s += entry("Selesai", "SUCCESS", 80, 440)
s += entry("ETL gagal", "ABORT", 540, 300, tags(message="Salah satu paket ETL gagal, lihat log", always_log_rows="N"))
hops += hop(prev, "Selesai")
s += "</entries><hops>" + hops + "</hops><notepads><notepad>" + tags(
    note="Dimensi dijalankan lebih dulu (P1-P3) supaya lookup surrogate key di fact (P4-P6) selalu berhasil.",
    xloc=80, yloc=60, width=560, heigth=30) + "</notepad></notepads></job>\n"
with open(os.path.join(OUT, "Job_ETL_Hotel.kjb"), "w", encoding="utf-8", newline="\n") as f:
    f.write(s)
print("tersimpan di", OUT, *sorted(os.listdir(OUT)), sep="\n  ")
