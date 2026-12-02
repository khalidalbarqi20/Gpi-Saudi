# -*- coding: utf-8 -*-
"""
لوحة النتائج المختصرة (Dashboard) - GBI
- أيقونات صغيرة: ضغطة = إظهار/إخفاء البيانات، ضغطة مطولة = تفاصيل أكثر.
- لا تحذف أي معلومة: العرض الكامل القديم يبقى متاحاً بزر في الصفحة.
"""
import json
import html as _h
import streamlit as st
import streamlit.components.v1 as components


def _e(v):
    return _h.escape(str(v if v is not None else ""))


def _li(items, icon="•", limit=None):
    items = list(items or [])
    if limit:
        items = items[:limit]
    if not items:
        return '<div class="muted">لا يوجد</div>'
    return "".join(f'<div class="li">{icon} {_e(i)}</div>' for i in items)


def _act_rows(acts, score_to_level, limit, reasons=False):
    out = []
    for i, act in enumerate((acts or [])[:limit], 1):
        sc = act.get("final_opportunity", act.get("opportunity_score", 0))
        lvl = score_to_level(sc)
        extra = ""
        if reasons:
            r = " • ".join(act.get("reasons", [])[:3])
            hl = score_to_level(act.get("harmony_score", 0))
            extra = (f'<div class="sub">{_e(r)}<br>منافسين: {_e(act.get("existing", 0))}'
                     f' | انسجام: {_e(hl["level"])}</div>')
        out.append(
            f'<div class="row"><div class="rn">{i}</div>'
            f'<div class="rc"><b>{_e(act.get("icon", ""))} {_e(act.get("cat_name", ""))}</b>{extra}</div>'
            f'<div class="pill" style="background:{lvl["color"]}22;color:{lvl["color"]}">{int(sc)}%</div></div>'
        )
    return "".join(out) or '<div class="muted">لا يوجد</div>'


def build_dashboard_data(a, pbc, lat, lng, radius, conf, score_to_level, categories, tools=None, verify=None):
    opp = int(a.get("opportunity_score", 0) or 0)
    sat = int(a.get("saturation_score", 0) or 0)
    dem = int(a.get("demand_score", 0) or 0)
    ol, sl, dl = score_to_level(opp), score_to_level(sat, reverse=True), score_to_level(dem)

    best = a.get("best_activities", []) or []
    worst = a.get("worst_activities", []) or []
    target = a.get("target_cat")
    ranked = a.get("all_ranked_activities", []) or best
    chosen = next((r for r in ranked if r.get("cat_key") == target), None) if target else None

    if chosen:
        final = int(chosen.get("final_opportunity", chosen.get("opportunity_score", 0)))
        final_label = _e(f'{chosen.get("icon", "")} {chosen.get("cat_name", "")}')
    elif best:
        final = int(best[0].get("final_opportunity", best[0].get("opportunity_score", 0)))
        final_label = _e(f'الأفضل: {best[0].get("icon", "")} {best[0].get("cat_name", "")}')
    else:
        final, final_label = opp, "فرصة الدخول"
    fl = score_to_level(final)

    total_places = sum(len(v) for v in pbc.values())
    gi = a.get("gov_info")
    gp = a.get("_gov_profile")
    gname = (gi or {}).get("name") or a.get("_gov_name", "") or "-"
    swot = a.get("swot") if isinstance(a.get("swot"), dict) else {}

    tiles = []

    # 📍 المنطقة
    lp = a.get("local_population", 0) or 0
    ld = a.get("local_density", 0) or 0
    area_char = a.get("area_character", "-")
    tiles.append({
        "icon": "📍", "label": "المنطقة", "val": _e(area_char),
        "tap": (f'<div class="kv"><span>نوع المنطقة</span><b>{_e(area_char)}</b></div>'
                f'<div class="kv"><span>السكان المحليون</span><b>~{int(lp):,}</b></div>'
                f'<div class="kv"><span>الكثافة المحلية</span><b>{_e(round(ld, 1) if isinstance(ld, (int, float)) else ld)} ن/كم²</b></div>'),
        "more": (f'<div class="kv"><span>الإحداثيات</span><b>{lat:.4f}, {lng:.4f}</b></div>'
                 f'<div class="kv"><span>نطاق التحليل</span><b>{_e(radius)} كم</b></div>'
                 f'<div class="kv"><span>عدد المحلات المرصودة</span><b>{total_places}</b></div>'
                 f'<div class="warn">⚠️ تقدير تقريبي - للدقة الكاملة يحتاج استبيان ميداني.</div>'),
    })

    # 🏛️ المحافظة
    if gi:
        d = gi["data"]
        gov_den = d["pop"] / d["area"] if d.get("area", 0) > 0 else 0
        tap = (f'<div class="kv"><span>المحافظة</span><b>{_e(gi["name"])}</b></div>'
               f'<div class="kv"><span>السكان</span><b>{d["pop"]:,}</b></div>'
               f'<div class="kv"><span>الكثافة</span><b>{gov_den:.1f} ن/كم²</b></div>')
        more = (f'<div class="kv"><span>المنطقة</span><b>{_e(d.get("region", "-"))}</b></div>'
                f'<div class="kv"><span>المساحة</span><b>{d["area"]:,} كم²</b></div>'
                f'<div class="kv"><span>المسافة للمركز</span><b>{_e(gi.get("distance_km", "-"))} كم</b></div>')
        if gp:
            tmap = {"none": "لا يوجد", "low": "منخفض", "medium": "متوسط", "high": "عالٍ", "very_high": "مرتفع جداً"}
            imap = {"low": "منخفض", "medium": "متوسط", "high": "مرتفع", "very_high": "مرتفع جداً"}
            yn = lambda x: "نعم" if x else "لا"
            more += (f'<div class="kv"><span>السياحة</span><b>{tmap.get(gp.get("tourism_level", "low"), "-")}</b></div>'
                     f'<div class="kv"><span>مستوى الدخل</span><b>{imap.get(gp.get("income_level", "medium"), "-")}</b></div>'
                     f'<div class="kv"><span>طريق عبور</span><b>{yn(gp.get("is_transit"))}</b></div>'
                     f'<div class="kv"><span>جامعة</span><b>{yn(gp.get("has_university"))}</b></div>'
                     f'<div class="kv"><span>زراعية</span><b>{yn(gp.get("agricultural"))}</b></div>')
            if gp.get("strong_sectors"):
                more += f'<div class="sub">🟢 قطاعات قوية: {_e(" • ".join(gp["strong_sectors"][:4]))}</div>'
            if gp.get("weak_sectors"):
                more += f'<div class="sub">🔴 قطاعات ضعيفة: {_e(" • ".join(gp["weak_sectors"][:3]))}</div>'
            if gp.get("notes"):
                more += f'<div class="sub">{_e(gp["notes"])}</div>'
        tiles.append({"icon": "🏛️", "label": "المحافظة", "val": _e(gname), "tap": tap, "more": more})

    # SWOT
    for key, icon, label, mark in [("strengths", "💪", "القوة", "✓"), ("weaknesses", "⚠️", "الضعف", "⚠️"),
                                   ("opportunities", "🌟", "الفرص", "🎯"), ("threats", "🚨", "التهديدات", "🚨")]:
        items = swot.get(key, []) or []
        tiles.append({"icon": icon, "label": label, "val": str(len(items)),
                      "tap": _li(items, mark, 3), "more": _li(items, mark)})

    # 🏆 / 🚫
    if best:
        tiles.append({"icon": "🏆", "label": "الأفضل", "val": f'{int(best[0].get("final_opportunity", best[0].get("opportunity_score", 0)))}%',
                      "tap": _act_rows(best, score_to_level, 3), "more": _act_rows(best, score_to_level, 5, True)})
    tiles.append({"icon": "🚫", "label": "مخاطرة", "val": str(len(worst)),
                  "tap": _act_rows(worst, score_to_level, 3), "more": _act_rows(worst, score_to_level, 6, True)})

    # 🗺️ المعالم السياحية (بعد التحقق: بدون مساجد وبدون قليلة الزيارة)
    if verify is not None:
        kept = pbc.get("tourist_attraction", []) or []
        removed = (verify or {}).get("tourism_removed_list", []) or []

        def _lm(p):
            rt = f' — ⭐ {_e(p.get("rating"))}' if p.get("rating") else ""
            rv = f' ({_e(p.get("reviews"))} مراجعة)' if p.get("reviews") else ""
            ok = "✅" if p.get("tourism_verified") else "❔"
            return f'<div class="li">{ok} {_e(p.get("name", ""))}<small>{rt}{rv}</small></div>'

        tap_l = "".join(_lm(p) for p in kept[:3]) or '<div class="muted">لا توجد معالم سياحية موثّقة في النطاق ✓</div>'
        more_l = "".join(_lm(p) for p in kept[:8]) or '<div class="muted">لا توجد معالم سياحية موثّقة في النطاق</div>'
        if removed:
            more_l += '<div class="grp" style="margin-top:10px"><b>🚫 استُبعد بعد التحقق</b>' + "".join(
                f'<div class="li">{_e(r.get("name", ""))}<br><small style="float:none">{_e(r.get("reason", ""))}</small></div>'
                for r in removed) + "</div>"
        more_l += '<div class="sub">✅ مؤكَّد من Google • ❔ مصدر بلا مراجعات (غير مؤكَّد)</div>'
        tiles.append({"icon": "🗺️", "label": "المعالم", "val": str(len(kept)), "tap": tap_l, "more": more_l})

    # 🏪 المحلات
    cats_sorted = sorted(pbc.items(), key=lambda x: -len(x[1]))
    chips = "".join(f'<span class="chip">{_e(categories[k]["icon"])} {_e(categories[k]["name"])} <b>{len(v)}</b></span>'
                    for k, v in cats_sorted[:10] if v and k in categories)
    more_shops = ""
    for k, v in cats_sorted:
        if not v or k not in categories:
            continue
        names = "".join(f'<div class="li">{_e(p.get("name", ""))} <small>{p.get("dist", 0):.2f} كم</small></div>' for p in v[:5])
        more_shops += f'<div class="grp"><b>{_e(categories[k]["icon"])} {_e(categories[k]["name"])} — {len(v)}</b>{names}</div>'
    tiles.append({"icon": "🏪", "label": "المحلات", "val": str(total_places),
                  "tap": chips or '<div class="muted">لا يوجد</div>', "more": more_shops or '<div class="muted">لا يوجد</div>'})

    # 🎯 الثقة
    cs = int((conf or {}).get("score", 0))
    factors = (conf or {}).get("factors", {}) or {}
    tiles.append({"icon": "🧭", "label": "الثقة", "val": f"{cs}%",
                  "tap": f'<div class="kv"><span>ثقة التحليل</span><b style="color:{_e((conf or {}).get("color", "#E8B44B"))}">{cs}% — {_e((conf or {}).get("level", ""))}</b></div>',
                  "more": "".join(f'<div class="kv"><span>{_e(k)}</span><b>{_e(v)}</b></div>' for k, v in factors.items())
                          or '<div class="muted">لا توجد تفاصيل</div>'})

    return {
        "final": final, "final_label": final_label, "final_color": fl["color"], "final_text": fl["level"],
        "gauges": [
            {"label": "فرصة الدخول", "v": opp, "c": ol["color"], "t": ol["level"]},
            {"label": "تشبع السوق", "v": sat, "c": sl["color"], "t": sl["level"]},
            {"label": "الطلب المتوقع", "v": dem, "c": dl["color"], "t": dl["level"]},
        ],
        "meta": {"coords": f"{lat:.4f}, {lng:.4f}", "radius": radius, "places": total_places, "conf": cs},
        "tiles": tiles,
        "tools": [{k: _e(v) for k, v in t.items() if k != "ms"} | {"ms": t.get("ms")} for t in (tools or [])],
    }


_TEMPLATE = r"""
<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#111827;--card:#202C3D;--card2:#1a2434;--acc:#E8B44B;--tx:#e5e7eb;--mut:#94a3b8;--line:#2d3b50}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:transparent;color:var(--tx);font-family:'Segoe UI',Tahoma,Arial,sans-serif;direction:rtl}
.wrap{background:var(--bg);border:1px solid var(--line);border-radius:20px;padding:14px}
.head{display:flex;justify-content:space-between;align-items:center;gap:8px}
.brand{font-size:20px;font-weight:900;color:#fff}.brand small{display:block;font-size:11px;color:var(--mut);font-weight:400}
.badge{background:#3a2a1f;color:#f59e0b;font-size:11px;padding:4px 10px;border-radius:999px;white-space:nowrap}
.hr{display:flex;align-items:center;gap:6px}
.tools{background:#ffffff0d;border:1px solid var(--line);color:var(--mut);border-radius:999px;padding:4px 9px;display:flex;align-items:center;gap:4px;font-size:11px;cursor:pointer;font-family:inherit;touch-action:manipulation}
.tools.ok{border-color:#10b98166}.tools.limited{border-color:#f59e0b88}.tools.fail{border-color:#ef444488}
.tools span{margin-inline-start:3px;color:#fff;font-weight:700}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:none;background:#64748b}
.dot.ok{background:#10b981;box-shadow:0 0 6px #10b98188}.dot.fail{background:#ef4444;box-shadow:0 0 6px #ef444488}.dot.limited{background:#f59e0b}.dot.off{background:#64748b}
.tr{padding:9px 0;border-bottom:1px solid #ffffff10}
.th{display:flex;align-items:center;gap:8px}.th b{flex:1;color:#fff}.th em{font-style:normal;font-size:11px;color:var(--mut)}
.td{margin:4px 0 0 0;color:#cbd5e1;font-size:12px;padding-inline-start:16px}
.tr .sub,.tr .warn{padding-inline-start:16px;margin-top:3px}
.meta{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
.m{background:var(--card);border-radius:12px;padding:8px 6px;text-align:center}
.m b{display:block;font-size:14px;color:#fff;direction:ltr}.m span{font-size:10px;color:var(--mut)}
.hero{display:grid;grid-template-columns:1.25fr 1fr 1fr 1fr;gap:8px;align-items:stretch}
.ring{background:var(--card);border-radius:14px;padding:8px 4px;text-align:center}
.ring svg{width:100%;max-width:84px;height:auto}
.ring .l{font-size:10px;color:var(--mut);margin-top:2px}.ring .t{font-size:11px;font-weight:700}
.hero .main svg{max-width:104px}
.hint{font-size:11px;color:var(--mut);text-align:center;margin:12px 0 8px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.tile{background:var(--card);border:1px solid transparent;border-radius:14px;padding:10px 4px 8px;text-align:center;cursor:pointer;
  user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;transition:.15s;touch-action:manipulation}
.tile .i{font-size:22px;line-height:1}.tile .lb{font-size:11px;color:var(--mut);margin-top:4px}
.tile .v{font-size:12px;font-weight:800;color:var(--acc);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 2px}
.tile.on{border-color:var(--acc);background:#27364b}.tile.press{transform:scale(.94)}
.panel{grid-column:1/-1;background:var(--card2);border:1px solid var(--line);border-radius:14px;padding:12px;display:none;font-size:13px;line-height:1.7}
.panel.show{display:block;animation:f .15s}@keyframes f{from{opacity:0;transform:translateY(-4px)}to{opacity:1}}
.ph{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;color:var(--acc);font-weight:800}
.ph button{background:none;border:1px solid var(--line);color:var(--mut);border-radius:8px;font-size:11px;padding:3px 8px}
.kv{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid #ffffff10}.kv span{color:var(--mut)}
.li{padding:4px 0;color:#cbd5e1}.li small{color:var(--acc);float:left}
.muted{color:var(--mut)}.sub{font-size:11px;color:var(--mut);margin-top:4px}
.warn{margin-top:8px;font-size:11px;color:#fbbf24}
.row{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #ffffff10}
.rn{width:22px;height:22px;border-radius:50%;background:#ffffff12;text-align:center;line-height:22px;font-size:11px;flex:none}
.rc{flex:1;min-width:0}.pill{padding:3px 9px;border-radius:999px;font-size:12px;font-weight:800;flex:none}
.chip{display:inline-block;background:#ffffff0f;border-radius:999px;padding:3px 9px;margin:2px;font-size:12px}.chip b{color:var(--acc)}
.grp{margin-bottom:10px}.grp>b{color:#fff;display:block;margin-bottom:2px}
.sheet-bg{position:fixed;inset:0;background:#000a;display:none;z-index:9;align-items:flex-end}
.sheet-bg.show{display:flex}
.sheet{background:var(--card2);width:100%;max-height:82%;overflow:auto;border-radius:20px 20px 0 0;padding:14px 14px 22px;border-top:2px solid var(--acc);animation:u .2s;font-size:13px;line-height:1.7}
@keyframes u{from{transform:translateY(40px);opacity:0}to{transform:none;opacity:1}}
.sh{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-size:15px;font-weight:800;color:var(--acc)}
.sh button{background:#ffffff14;border:0;color:#fff;border-radius:50%;width:30px;height:30px;font-size:15px}
@media(min-width:700px){.grid{grid-template-columns:repeat(6,1fr)}.ring svg{max-width:110px}}
</style></head><body>
<div class="wrap" id="root"></div>
<div class="sheet-bg" id="bg"><div class="sheet" id="sheet"></div></div>
<script>
const D=__DATA__;
const COLS=window.innerWidth>=700?6:4;
function ring(v,c,r,sw){const C=2*Math.PI*r,o=C*(1-Math.max(0,Math.min(100,v))/100);
 return `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="${r}" fill="none" stroke="#ffffff14" stroke-width="${sw}"/>
 <circle cx="50" cy="50" r="${r}" fill="none" stroke="${c}" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${o}" transform="rotate(-90 50 50)"/>
 <text x="50" y="57" text-anchor="middle" font-size="22" font-weight="800" fill="#fff">${v}%</text></svg>`}
const T=D.tools||[];const SL={ok:'يعمل',fail:'لا يعمل',limited:'تنبيه',off:'غير مفعّل'};
const worst=T.some(t=>t.state==='fail')?'fail':T.some(t=>t.state==='limited')?'limited':T.some(t=>t.state==='ok')?'ok':'off';
const toolsChip=T.length?`<button class="tools ${worst}" id="tb" aria-label="حالة الأدوات">${T.map(t=>`<i class="dot ${t.state}"></i>`).join('')}<span>${T.filter(t=>t.state==='ok').length}/${T.length}</span></button>`:'';
let h=`<div class="head"><div class="brand">📊 GBI<small>تحليل المواقع التجارية</small></div><div class="hr">${toolsChip}<span class="badge">تحليل أولي</span></div></div>
<div class="meta"><div class="m"><b>${D.meta.places}</b><span>محل مرصود</span></div><div class="m"><b>${D.meta.radius} كم</b><span>نطاق التحليل</span></div><div class="m"><b>${D.meta.conf}%</b><span>ثقة التحليل</span></div></div>
<div class="hero"><div class="ring main">${ring(D.final,D.final_color,40,9)}<div class="t" style="color:${D.final_color}">${D.final_text}</div><div class="l">${D.final_label}</div></div>`;
D.gauges.forEach(g=>{h+=`<div class="ring">${ring(g.v,g.c,38,9)}<div class="t" style="color:${g.c}">${g.t}</div><div class="l">${g.label}</div></div>`});
h+=`</div><div class="hint">اضغط أيقونة للعرض / الإخفاء • اضغط مطولاً لتفاصيل أكثر</div><div class="grid" id="grid">`;
const rows=Math.ceil(D.tiles.length/COLS);
D.tiles.forEach((t,i)=>{const r=Math.floor(i/COLS),c=i%COLS;
 h+=`<div class="tile" data-i="${i}" style="order:${r*10+c}"><div class="i">${t.icon}</div><div class="lb">${t.label}</div><div class="v">${t.val}</div></div>`});
for(let r=0;r<rows;r++)h+=`<div class="panel" id="p${r}" style="order:${r*10+9}"></div>`;
h+=`</div>`;
document.getElementById('root').innerHTML=h;

let openI=null;
function closeAll(){document.querySelectorAll('.panel').forEach(p=>p.classList.remove('show'));document.querySelectorAll('.tile').forEach(t=>t.classList.remove('on'));openI=null;fit()}
function toggle(i){
 if(openI===i){closeAll();return}
 closeAll();const t=D.tiles[i],r=Math.floor(i/COLS),p=document.getElementById('p'+r);
 p.innerHTML=`<div class="ph"><span>${t.icon} ${t.label}</span><button onclick="closeAll()">إخفاء</button></div>${t.tap}<div class="sub" style="margin-top:8px">اضغط مطولاً على الأيقونة للمزيد</div>`;
 p.classList.add('show');document.querySelector(`.tile[data-i="${i}"]`).classList.add('on');openI=i;fit();
 p.scrollIntoView({block:'nearest',behavior:'smooth'})}
function place(){const bg=document.getElementById('bg');let top=0,bot=window.innerHeight;
 try{const r=window.frameElement.getBoundingClientRect(),ph=window.parent.innerHeight;
  const t=Math.max(0,-r.top),b=Math.min(r.height,ph-r.top);if(b-t>160){top=t;bot=b}}catch(e){}
 bg.style.top=top+'px';bg.style.bottom=Math.max(0,window.innerHeight-bot)+'px'}
function openSheet(title,body){
 document.getElementById('sheet').innerHTML=`<div class="sh"><span>${title}</span><button onclick="closeSheet()">✕</button></div>${body}`;
 place();document.getElementById('bg').classList.add('show')}
function sheet(i){const t=D.tiles[i];openSheet(`${t.icon} ${t.label}`,t.more)}
function toolsSheet(){
 const rows=T.map(t=>`<div class="tr"><div class="th"><i class="dot ${t.state}"></i><b>${t.icon} ${t.name}</b><em>${SL[t.state]||''}${t.ms?' • '+t.ms+'ms':''}</em></div><div class="td">${t.detail}</div>${t.run?`<div class="sub">📊 ${t.run}</div>`:''}${t.hint?`<div class="warn">💡 ${t.hint}</div>`:''}</div>`).join('');
 openSheet('🛠️ حالة الأدوات',rows+'<div class="sub" style="margin-top:8px">الفحص حيّ ويُحدَّث كل 15 دقيقة • زر «🔄 فحص الأدوات» تحت اللوحة يعيده الآن</div>')}
function closeSheet(){document.getElementById('bg').classList.remove('show')}
try{window.parent.addEventListener('scroll',()=>{if(document.getElementById('bg').classList.contains('show'))place()},true)}catch(e){}
document.getElementById('bg').addEventListener('click',e=>{if(e.target.id==='bg')closeSheet()});
const _tb=document.getElementById('tb');if(_tb)_tb.addEventListener('click',toolsSheet);

document.querySelectorAll('.tile').forEach(el=>{
 let timer=null,long=false,moved=false,sx=0,sy=0;const i=+el.dataset.i;
 const start=e=>{long=false;moved=false;const p=e.touches?e.touches[0]:e;sx=p.clientX;sy=p.clientY;el.classList.add('press');
  timer=setTimeout(()=>{long=true;el.classList.remove('press');if(navigator.vibrate)navigator.vibrate(25);sheet(i)},550)};
 const move=e=>{const p=e.touches?e.touches[0]:e;if(Math.abs(p.clientX-sx)>10||Math.abs(p.clientY-sy)>10){moved=true;clearTimeout(timer);el.classList.remove('press')}};
 const end=e=>{clearTimeout(timer);el.classList.remove('press');if(!long&&!moved)toggle(i);if(e.cancelable)e.preventDefault()};
 el.addEventListener('touchstart',start,{passive:true});el.addEventListener('touchmove',move,{passive:true});
 el.addEventListener('touchend',end);el.addEventListener('touchcancel',()=>{clearTimeout(timer);el.classList.remove('press')});
 el.addEventListener('mousedown',start);el.addEventListener('mousemove',move);el.addEventListener('mouseup',end);
 el.addEventListener('mouseleave',()=>{clearTimeout(timer);el.classList.remove('press')});
 el.addEventListener('contextmenu',e=>e.preventDefault());
});
function fit(){try{const H=Math.ceil(document.getElementById('root').getBoundingClientRect().height)+2;
 const f=window.frameElement;if(f&&parseInt(f.style.height||f.offsetHeight)!==H)f.style.height=H+'px'}catch(e){}}
new ResizeObserver(fit).observe(document.getElementById('root'));window.addEventListener('load',fit);window.addEventListener('resize',fit);fit();
</script></body></html>
"""


def render_dashboard(a, pbc, lat, lng, radius, conf, score_to_level, categories, tools=None, verify=None):
    data = build_dashboard_data(a, pbc, lat, lng, radius, conf, score_to_level, categories, tools, verify)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    components.html(_TEMPLATE.replace("__DATA__", payload), height=640, scrolling=False)
