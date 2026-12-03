# -*- coding: utf-8 -*-
"""
سياق المنطقة - Gpi-Saudi
يجمع بيانات حقيقية عن الموقع من مصدر مناسب لكل نوع، وكل قسم مستقل (فشل قسم لا يوقف الباقي):

  المناخ         ← Open-Meteo (بيانات فعلية لآخر 3 سنوات كاملة)
  الطرق          ← OpenStreetMap/Overpass (هل يمر طريق سفر؟ وكم يبعد؟)
  السياحة        ← Google Places (بحث نصي) + فلتر المساجد/قليل الزيارة
  الثقافة/المجتمع ← Gemini + بحث Google (ملخص بمصادر، للاطلاع فقط)
  حركة السوق     ← مؤشر من مراجعات Google للمحلات المرصودة

القاعدة: الأرقام من مصادرها، والاستنتاجات تُكتب بوضوح أنها استنتاج، ولا يُكتب شيء بلا مصدر.
"""
import math
import re
import time
import datetime as _dt
import requests

def _noop_cache(ttl):
    def deco(f):
        f.clear = lambda: None
        return f
    return deco


try:
    import streamlit as _st
    _st.cache_data  # موجود في Streamlit >= 1.18
    def _cache(ttl):
        return _st.cache_data(ttl=ttl, show_spinner=False)
except Exception:  # pragma: no cover
    _cache = _noop_cache

UA = {"User-Agent": "GpiSaudi/1.0 (location analysis)"}
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


class _Fail(Exception):
    """فشل جلب قسم (الرسالة عربية وتظهر للمستخدم). الاستثناءات لا تُخزَّن في الكاش."""


def _scrub(text, *secrets):
    text = str(text or "")
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text[:160]


def _row(id_, name, icon, state, detail, hint="", ms=None, run=""):
    return {"id": id_, "name": name, "icon": icon, "state": state,
            "detail": detail, "hint": hint, "ms": ms, "run": run}


def _http_fail(e):
    if isinstance(e, requests.exceptions.Timeout):
        return _Fail("انتهت مهلة الاتصال")
    return _Fail("تعذّر الاتصال بالخدمة")


# ═════════════════════════ المناخ (Open-Meteo) ═════════════════════════
@_cache(30 * 86400)
def _climate_raw(lat2, lng2, y0, y1):
    try:
        r = requests.get(
            "https://archive-api.open-meteo.com/v1/archive",
            params={"latitude": lat2, "longitude": lng2,
                    "start_date": f"{y0}-01-01", "end_date": f"{y1}-12-31",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                    "timezone": "auto"},
            headers=UA, timeout=20)
    except requests.exceptions.RequestException as e:
        raise _http_fail(e)
    if r.status_code == 429:
        raise _Fail("تجاوز حد الطلبات (429)")
    if r.status_code != 200:
        raise _Fail(f"رد غير متوقع ({r.status_code})")
    try:
        j = r.json()
        d = j["daily"]
        times, tx, tn, pr = d["time"], d["temperature_2m_max"], d["temperature_2m_min"], d["precipitation_sum"]
    except Exception:
        raise _Fail("بيانات المناخ غير مكتملة")
    return _summarize_climate(times, tx, tn, pr, j.get("elevation"), y0, y1)


def _summarize_climate(times, tx, tn, pr, elevation, y0, y1):
    mx = [[] for _ in range(12)]
    mn = [[] for _ in range(12)]
    rain = [0.0] * 12
    hot40 = hot45 = frost = rain_days = 0
    for t, a, b, p in zip(times, tx, tn, pr):
        m = int(t[5:7]) - 1
        if a is not None:
            mx[m].append(a)
            hot40 += a >= 40
            hot45 += a >= 45
        if b is not None:
            mn[m].append(b)
            frost += b <= 0
        if p is not None:
            rain[m] += p
            rain_days += p >= 1
    if not any(mx):
        raise _Fail("بيانات المناخ فارغة")
    years = max(1, y1 - y0 + 1)
    avg = lambda L: (sum(L) / len(L)) if L else None
    months = []
    for i in range(12):
        months.append({"m": i + 1, "name": MONTHS_AR[i],
                       "tmax": round(avg(mx[i]), 1) if mx[i] else None,
                       "tmin": round(avg(mn[i]), 1) if mn[i] else None,
                       "rain": round(rain[i] / years, 1)})
    valid = [m for m in months if m["tmax"] is not None and m["tmin"] is not None]
    hottest = max(valid, key=lambda m: m["tmax"])
    coldest = min(valid, key=lambda m: m["tmin"])
    mean_temp = round(sum((m["tmax"] + m["tmin"]) / 2 for m in valid) / len(valid), 1)
    hot_months = [m["name"] for m in valid if m["tmax"] >= 38]
    comfort = [m["name"] for m in valid if 18 <= m["tmax"] <= 32]
    annual_rain = round(sum(rain) / years)
    # استنتاجات (واضحة أنها استنتاج وليست بيانات)
    notes = []
    if len(hot_months) >= 3:
        notes.append(f"صيف طويل شديد الحرارة ({len(hot_months)} أشهر فوق 38°): الأنشطة الخارجية تتركز مساءً، "
                     "والطلب على المشروبات الباردة والأماكن المكيّفة أعلى.")
    elif hot_months:
        notes.append(f"أشهر شديدة الحرارة: {'، '.join(hot_months)}.")
    if coldest["tmin"] <= 5:
        notes.append(f"شتاء بارد ليلاً ({coldest['name']} ≈ {coldest['tmin']}°): طلب موسمي على المشروبات الساخنة والمستلزمات الشتوية.")
    if annual_rain < 100:
        notes.append("مناخ جاف (أمطار قليلة جداً): الأمطار حدث نادر يغيّر الحركة مؤقتاً.")
    elif annual_rain >= 300:
        notes.append("أمطار ملحوظة موسمياً: تؤثر على الحركة والأنشطة الخارجية.")
    if len(comfort) >= 5:
        notes.append(f"فترة مريحة للأنشطة الخارجية طويلة نسبياً ({len(comfort)} أشهر).")
    return {"months": months, "mean_temp": mean_temp,
            "hottest": {"name": hottest["name"], "tmax": hottest["tmax"]},
            "coldest": {"name": coldest["name"], "tmin": coldest["tmin"]},
            "hot_days_40": round(hot40 / years), "hot_days_45": round(hot45 / years),
            "frost_days": round(frost / years), "rain_days": round(rain_days / years),
            "annual_rain": annual_rain, "elevation": round(elevation) if elevation is not None else None,
            "comfort_months": comfort, "hot_months": hot_months, "notes": notes,
            "years": f"{y0}–{y1}", "source": "Open-Meteo (بيانات فعلية)"}


def get_climate(lat, lng):
    y1 = _dt.date.today().year - 1
    y0 = y1 - 2
    t0 = time.time()
    try:
        out = dict(_climate_raw(round(lat, 2), round(lng, 2), y0, y1))
        out["ok"] = True
    except _Fail as e:
        out = {"ok": False, "error": str(e)}
    except Exception:
        out = {"ok": False, "error": "خطأ غير متوقع"}
    out["ms"] = int((time.time() - t0) * 1000)
    return out


# ═════════════════════════ الطرق (Overpass) ═════════════════════════
_OVERPASS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter"]
_HW_AR = {"motorway": "طريق سريع", "trunk": "طريق رئيسي بين المدن",
          "primary": "طريق رئيسي", "secondary": "طريق ثانوي"}


def _seg_dist_m(lat, lng, a, b):
    """أقرب مسافة (متر) من نقطة إلى قطعة مستقيمة a-b (إسقاط محلي مسطّح كافٍ لمسافات الكيلومترات)."""
    k = 111320.0
    cx = math.cos(math.radians(lat))
    px, py = 0.0, 0.0
    ax, ay = (a[1] - lng) * k * cx, (a[0] - lat) * k
    bx, by = (b[1] - lng) * k * cx, (b[0] - lat) * k
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(ax + t * dx - px, ay + t * dy - py)


def _way_dist_m(lat, lng, geom):
    pts = [(g["lat"], g["lon"]) for g in geom if "lat" in g and "lon" in g]
    if not pts:
        return None
    if len(pts) == 1:
        return _seg_dist_m(lat, lng, pts[0], pts[0])
    return min(_seg_dist_m(lat, lng, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


@_cache(7 * 86400)
def _roads_raw(lat3, lng3, radius_m):
    q = (f'[out:json][timeout:25];way["highway"~"^(motorway|trunk|primary)$"]'
         f'(around:{int(radius_m)},{lat3},{lng3});out tags geom 150;')
    last = "تعذّر الاتصال بالخدمة"
    data = None
    for url in _OVERPASS:
        try:
            r = requests.post(url, data={"data": q}, headers=UA, timeout=20)
        except requests.exceptions.RequestException as e:
            last = str(_http_fail(e))
            continue
        if r.status_code == 200:
            try:
                data = r.json()
                break
            except Exception:
                last = "رد غير مفهوم من الخادم"
        else:
            last = f"رد غير متوقع ({r.status_code})"
    if data is None:
        raise _Fail(last)
    roads = {}
    for el in data.get("elements", []):
        tags = el.get("tags", {}) or {}
        hw = tags.get("highway")
        d = _way_dist_m(lat3, lng3, el.get("geometry", []) or [])
        if hw not in _HW_AR or d is None:
            continue
        name = tags.get("name:ar") or tags.get("name") or ""
        ref = tags.get("ref") or ""
        key = ref or name or hw
        cur = roads.get(key)
        if cur is None or d < cur["dist_m"]:
            roads[key] = {"name": name, "ref": ref, "highway": hw, "cls": _HW_AR[hw],
                          "dist_m": int(d), "lanes": tags.get("lanes", ""), "maxspeed": tags.get("maxspeed", "")}
    lst = sorted(roads.values(), key=lambda x: x["dist_m"])[:6]
    intercity = [r for r in lst if r["highway"] in ("motorway", "trunk") or (r["highway"] == "primary" and r["ref"])]
    return {"roads": lst, "nearest": lst[0] if lst else None,
            "travel_road": bool(intercity), "travel_nearest": intercity[0] if intercity else None,
            "radius_km": round(radius_m / 1000), "source": "OpenStreetMap"}


def get_roads(lat, lng, radius_m=10000):
    t0 = time.time()
    try:
        out = dict(_roads_raw(round(lat, 3), round(lng, 3), int(radius_m)))
        out["ok"] = True
    except _Fail as e:
        out = {"ok": False, "error": str(e)}
    except Exception:
        out = {"ok": False, "error": "خطأ غير متوقع"}
    out["ms"] = int((time.time() - t0) * 1000)
    return out


# ═════════════ السياحة الموثّقة للمحافظة (Google Text Search) ═════════════
def _hav_km(la1, lo1, la2, lo2):
    p1, p2 = math.radians(la1), math.radians(la2)
    dl = math.radians(lo2 - lo1)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _tourism_level(n, reviews):
    if n == 0:
        return "none"
    if n >= 10 and reviews >= 10000:
        return "very_high"
    if n >= 6 and reviews >= 2000:
        return "high"
    if n >= 3 and reviews >= 300:
        return "medium"
    return "low"


@_cache(7 * 86400)
def _tourism_raw(gov, lat2, lng2, key):
    from tools_status import verify_tourist_places
    body = {"textQuery": f"معالم سياحية في {gov}", "languageCode": "ar", "maxResultCount": 20,
            "locationBias": {"circle": {"center": {"latitude": lat2, "longitude": lng2}, "radius": 50000.0}}}
    try:
        r = requests.post(
            "https://places.googleapis.com/v1/places:searchText", json=body, timeout=12,
            headers={"Content-Type": "application/json", "X-Goog-Api-Key": key,
                     "X-Goog-FieldMask": "places.id,places.displayName,places.rating,places.userRatingCount,"
                                         "places.types,places.primaryType,places.location"})
    except requests.exceptions.RequestException as e:
        raise _http_fail(e)
    if r.status_code != 200:
        try:
            msg = _scrub((r.json().get("error") or {}).get("message", ""), key)
        except Exception:
            msg = ""
        low = msg.lower()
        if "has not been used" in low or "disabled" in low:
            raise _Fail("Places API (New) غير مفعّلة")
        if "api key not valid" in low:
            raise _Fail("مفتاح Google غير صالح")
        raise _Fail(f"رد غير متوقع ({r.status_code})")
    places = []
    for p in (r.json().get("places") or []):
        nm = (p.get("displayName") or {}).get("text", "")
        if not nm:
            continue
        loc = p.get("location") or {}
        if loc.get("latitude") is not None and loc.get("longitude") is not None:
            if _hav_km(lat2, lng2, loc["latitude"], loc["longitude"]) > 60:
                continue  # بعيد عن الموقع: لا يُحسب دليلاً على المحافظة
        places.append({"name": nm, "rating": p.get("rating"), "reviews": p.get("userRatingCount"),
                       "types": p.get("types") or [], "primary_type": p.get("primaryType"),
                       "sources": ["google_places"], "source": "google_places"})
    kept, removed = verify_tourist_places(places)
    total_reviews = sum(int(k.get("reviews") or 0) for k in kept)
    kept.sort(key=lambda k: -(int(k.get("reviews") or 0)))
    return {"level": _tourism_level(len(kept), total_reviews), "checked": len(places),
            "kept": [{"name": k["name"], "rating": k.get("rating"), "reviews": k.get("reviews")} for k in kept[:8]],
            "kept_count": len(kept), "total_reviews": total_reviews, "removed": removed[:8],
            "source": "Google Places (بحث نصي)"}


def get_tourism_evidence(gov, lat, lng, google_key):
    if not google_key:
        return {"ok": False, "error": "مفتاح Google غير مضاف", "off": True}
    if not gov:
        return {"ok": False, "error": "اسم المحافظة غير معروف", "off": True}
    t0 = time.time()
    try:
        out = dict(_tourism_raw(gov, round(lat, 2), round(lng, 2), google_key))
        out["ok"] = True
    except _Fail as e:
        out = {"ok": False, "error": str(e)}
    except Exception:
        out = {"ok": False, "error": "خطأ غير متوقع"}
    out["ms"] = int((time.time() - t0) * 1000)
    return out


# ═════════════ الثقافة والمجتمع (Gemini + بحث Google، بمصادر) ═════════════
_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


@_cache(30 * 86400)
def _culture_raw(gov, region, key):
    prompt = (
        f"المنطقة: {gov}" + (f" ({region})" if region else "") + " في المملكة العربية السعودية.\n"
        "استخدم نتائج بحث Google فقط، ولا تذكر أي معلومة لم تجدها في النتائج. اكتب بالعربية، "
        "حتى 6 نقاط قصيرة جداً (كل نقطة سطر يبدأ بـ -) عن: الطابع الاجتماعي والثقافي، "
        "عادات الشراء والاستهلاك، المواسم والمناسبات المؤثرة على الأسواق، النشاط الاقتصادي الغالب، "
        "والسياحة الفعلية إن وُجدت. إن لم تجد معلومة موثوقة عن نقطة اكتب «غير متوفر» لها. "
        "المساجد ليست معالم سياحية. بدون مقدمة ولا خاتمة.")
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.2}}
    try:
        r = requests.post(_GEMINI_URL, params={"key": key}, json=body, timeout=45)
    except requests.exceptions.RequestException as e:
        raise _http_fail(e)
    if r.status_code != 200:
        try:
            msg = _scrub((r.json().get("error") or {}).get("message", ""), key)
        except Exception:
            msg = ""
        if r.status_code == 429:
            raise _Fail("تجاوز حصة Gemini (429)")
        if r.status_code in (400, 403) and ("api key" in msg.lower() or "permission" in msg.lower()):
            raise _Fail("مفتاح Gemini غير صالح أو ممنوع")
        raise _Fail(f"رد غير متوقع ({r.status_code})")
    try:
        cand = (r.json().get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content", {}).get("parts") or []))
        chunks = (cand.get("groundingMetadata") or {}).get("groundingChunks") or []
    except Exception:
        raise _Fail("رد غير مفهوم من Gemini")
    sources, seen = [], set()
    for c in chunks:
        w = c.get("web") or {}
        t = (w.get("title") or "").strip()
        if t and t not in seen:
            seen.add(t)
            sources.append(t)
    if not sources:  # بلا مصادر = لم يبحث فعلاً = لا نعرض كلاماً غير موثّق
        raise _Fail("لم يجد مصادر بحث - لا يُعرض ملخص بلا مصدر")
    bullets = [re.sub(r"^[\-\*•\d\.\)\s]+", "", ln).strip() for ln in text.splitlines()]
    bullets = [b for b in bullets if len(b) > 3 and "غير متوفر" not in b][:6]
    if not bullets:
        raise _Fail("لا معلومات موثوقة وجدها البحث")
    return {"bullets": bullets, "sources": sources[:6], "source": "Gemini + بحث Google"}


def get_culture(gov, region, gemini_key):
    if not gemini_key:
        return {"ok": False, "error": "مفتاح Gemini غير مضاف", "off": True}
    if not gov:
        return {"ok": False, "error": "اسم المحافظة غير معروف", "off": True}
    t0 = time.time()
    try:
        out = dict(_culture_raw(gov, region or "", gemini_key))
        out["ok"] = True
    except _Fail as e:
        out = {"ok": False, "error": str(e)}
    except Exception:
        out = {"ok": False, "error": "خطأ غير متوقع"}
    out["ms"] = int((time.time() - t0) * 1000)
    return out


# ═════════════ حركة السوق (مؤشر من مراجعات Google) ═════════════
def market_activity(pbc, categories=None):
    """مؤشر تقديري: عدد المراجعات = حجم الإقبال. يعتمد على المحلات التي لها بيانات Google."""
    cat_rev, total_rev, rated, rating_sum, total = {}, 0, 0, 0.0, 0
    for cat, places in (pbc or {}).items():
        for p in places or []:
            total += 1
            rv = int(p.get("reviews") or 0)
            if rv:
                cat_rev[cat] = cat_rev.get(cat, 0) + rv
                total_rev += rv
            if p.get("rating"):
                rated += 1
                rating_sum += float(p["rating"])
    if not total_rev:
        return {"ok": False, "error": "لا توجد بيانات مراجعات (تظهر عند توفر بيانات Google)", "total_places": total}
    level = ("ضعيفة" if total_rev < 50 else "متوسطة" if total_rev < 300
             else "جيدة" if total_rev < 1500 else "قوية")
    top = sorted(cat_rev.items(), key=lambda x: -x[1])[:8]
    out_top = []
    for k, v in top:
        c = (categories or {}).get(k, {})
        out_top.append({"cat": k, "name": c.get("name", k), "icon": c.get("icon", ""), "reviews": v})
    return {"ok": True, "level": level, "total_reviews": total_rev, "rated_places": rated,
            "avg_rating": round(rating_sum / rated, 2) if rated else None, "total_places": total,
            "top": out_top, "source": "مراجعات Google للمحلات المرصودة"}


# ═════════════════════════ التجميع ═════════════════════════
def build_context(lat, lng, radius_km, gov, region, pbc, google_key, gemini_key, categories=None):
    """يجلب الأقسام بالتوازي (كل قسم مستقل). يُستدعى مرة لكل تحليل ويُحفظ داخل نتيجة التحليل."""
    from concurrent.futures import ThreadPoolExecutor
    road_r = int(max(10000, radius_km * 2000))
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_cl = ex.submit(get_climate, lat, lng)
        f_rd = ex.submit(get_roads, lat, lng, road_r)
        f_to = ex.submit(get_tourism_evidence, gov, lat, lng, google_key)
        f_cu = ex.submit(get_culture, gov, region, gemini_key)
        ctx = {"climate": f_cl.result(), "roads": f_rd.result(),
               "tourism": f_to.result(), "culture": f_cu.result()}
    ctx["market"] = market_activity(pbc, categories)
    return ctx


def _state_of(sec):
    if sec.get("ok"):
        return "ok"
    return "off" if sec.get("off") else "fail"


def merge_status(tools, ctx):
    """يضيف حالة مصادر السياق لقائمة الأدوات (شارة الزاوية) ويربط بحث السياحة بأداة البحث."""
    tools = [dict(t) for t in (tools or [])]
    if not ctx:
        return tools
    to = ctx.get("tourism") or {}
    for t in tools:
        if t.get("id") == "google_search" and to:
            if to.get("ok"):
                t["run"] = (f"سياحة المحافظة: وُثّق {to.get('kept_count', 0)} معلم من {to.get('checked', 0)}"
                            f" • حُذف {len(to.get('removed', []))}")
            elif not to.get("off"):
                t["state"] = "fail"
                t["detail"] = to.get("error", "فشل")
                t["hint"] = "بحث السياحة للمحافظة فشل في هذا التحليل"
    spec = [("meteo", "Open-Meteo (المناخ)", "🌡️", "climate", ""),
            ("overpass", "OpenStreetMap (الطرق)", "🛣️", "roads", "تحقق من الشبكة أو أعد الفحص"),
            ("gemini", "Gemini + بحث Google (ثقافة)", "🎭", "culture", "")]
    for id_, name, icon, key, hint in spec:
        sec = ctx.get(key) or {}
        if not sec:
            continue
        st_ = _state_of(sec)
        if st_ == "ok":
            tools.append(_row(id_, name, icon, "ok", "يعمل - بيانات مستلمة", ms=sec.get("ms")))
        elif st_ == "off":
            h = "أضف GEMINI_API_KEY في secrets" if key == "culture" else hint
            tools.append(_row(id_, name, icon, "off", sec.get("error", "غير مفعّل"), h))
        else:
            tools.append(_row(id_, name, icon, "fail", sec.get("error", "فشل"), hint, ms=sec.get("ms")))
    return tools
