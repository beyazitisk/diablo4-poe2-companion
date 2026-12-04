from __future__ import annotations

import re
from dataclasses import dataclass, field

from d4companion.builds.schema import BuildProfile, SkillAllocation

# Tactical combat role priority order for chaining any subset of Diablo IV skills
# 1. Pre-buff / Defensive upkeep (cast before engaging or keep active)
# 2. Summon / Conjuration setup (Hydra, Skeletons, Wolves, etc.)
# 3. Combo-Point / Resource builder (when paired with Combo Points or when generator feeds spender)
# 4. Debuff / Curse / Pull / Imbuement setup (apply BEFORE main damage/channel!)
# 5. Primary Damage / Core / Channel skill
# (Separate callouts: Boss/Elite Ultimate Burst + Mobility/Emergency Escape)

_CHANNEL_SKILLS = {
    "dance of knives",
    "whirlwind",
    "incinerate",
    "lightning storm",
    "stone burst",
    "decompose",
}

_PRIMARY_DPS_SKILLS = {
    "dance of knives",
    "whirlwind",
    "hammer of the ancients",
    "upheaval",
    "rend",
    "double swing",
    "mighty throw",
    "twisting blades",
    "barrage",
    "rapid fire",
    "penetrating shot",
    "flurry",
    "chain lightning",
    "charged bolts",
    "ball lightning",
    "frozen orb",
    "blizzard",
    "fireball",
    "firewall",
    "incinerate",
    "meteor",
    "ice shards",
    "pulverize",
    "landslide",
    "lightning storm",
    "tornado",
    "shred",
    "boulder",
    "stone burst",
    "bone spear",
    "bone spirit",
    "blood surge",
    "blood lance",
    "blight",
    "sever",
    "quill volley",
    "crushing hand",
    "touch of death",
    "rake",
    "stinger",
    "payback",
    "blessed hammer",
    "blessed shield",
    "zeal",
    "fist of the heavens",
    "holy bolt",
}

_OPENER_BUFF_SKILLS = {
    "dark shroud",
    "war cry",
    "rallying cry",
    "challenging shout",
    "ice armor",
    "earthen bulwark",
    "blood howl",
    "cyclone armor",
    "armored hide",
    "ravager",
    "scourge",
    "toxic skin",
    "fanaticism aura",
    "holy light aura",
    "defiance aura",
    "concealment",
}

_DEBUFF_IMBUEMENT_SKILLS = {
    "poison imbuement",
    "shadow imbuement",
    "cold imbuement",
    "corpse tendrils",
    "decrepify",
    "iron maiden",
    "frost nova",
    "vortex",
    "ground stomp",
    "steel grasp",
    "caltrops",
    "smoke grenade",
    "poison creeper",
    "debilitating roar",
    "hurricane",
    "corpse explosion",
    "blighted corpse explosion",
    "rabies",
    "counterattack",
}

_ULTIMATE_BURST_SKILLS = {
    "shadow clone",
    "death trap",
    "rain of arrows",
    "wrath of the berserker",
    "call of the ancients",
    "iron maelstrom",
    "inferno",
    "unstable currents",
    "deep freeze",
    "grizzly rage",
    "cataclysm",
    "petrify",
    "lacerate",
    "army of the dead",
    "bone storm",
    "blood wave",
    "soulrift",
    "the hunter",
    "the devourer",
    "the seeker",
    "the protector",
}

_GENERATOR_SKILLS = {
    "blade shift",
    "puncture",
    "invigorating strike",
    "forceful arrow",
    "heartseeker",
    "lunging strike",
    "bash",
    "flay",
    "frenzy",
    "fire bolt",
    "frost bolt",
    "spark",
    "arc lash",
    "storm strike",
    "wind shear",
    "earth spike",
    "maul",
    "claw",
    "reap",
    "decompose",
    "hemorrhage",
    "bone splinters",
    "thrash",
    "rock splitter",
    "withering fist",
    "thunderspike",
}

_MOBILITY_ESCAPE_SKILLS = {
    "dash",
    "shadow step",
    "teleport",
    "leap",
    "charge",
    "trample",
    "blood mist",
    "flame shield",
    "iron skin",
    "soar",
    "evasive swipe",
    "falling star",
    "rushing claw",
}

_SUMMON_SKILLS = {
    "hydra",
    "lightning spear",
    "ice blades",
    "familiar",
    "raise skeleton",
    "golem",
    "wolves",
    "ravens",
}


@dataclass(frozen=True)
class ComboStep:
    skill: str
    keybind: str | None = None
    role: str = "primary"  # buff | summon | builder | setup | primary | burst | mobility
    tag: str = ""  # Short action cue: "Keep Up", "Imbue", "×3 Combo", "Channel", "Main DPS"


@dataclass
class SkillComboRecommendation:
    is_partial: bool = False
    unlocked_count: int = 0
    total_bar_count: int = 0
    current_skills: list[str] = field(default_factory=list)
    combo_steps: list[ComboStep] = field(default_factory=list)
    boss_burst: list[ComboStep] = field(default_factory=list)
    reactive_skills: list[ComboStep] = field(default_factory=list)
    synergy_tip: str = ""
    guide_tips: list[str] = field(default_factory=list)
    next_unlock_text: str = ""


def _classify_skill_role(skill_name: str, cluster: str = "") -> str:
    low = skill_name.strip().lower()
    if low in _PRIMARY_DPS_SKILLS:
        return "primary"
    if low in _DEBUFF_IMBUEMENT_SKILLS:
        return "setup"
    if low in _OPENER_BUFF_SKILLS:
        return "buff"
    if low in _ULTIMATE_BURST_SKILLS:
        return "burst"
    if low in _SUMMON_SKILLS:
        return "summon"
    if low in _MOBILITY_ESCAPE_SKILLS:
        return "mobility"
    if low in _GENERATOR_SKILLS:
        return "builder"

    # Cluster fallback for any new / Paladin / Warlock / custom skills
    cl = cluster.strip().lower()
    if cl == "ultimate":
        return "burst"
    if cl in ("core", "mastery", "major destruction", "wrath"):
        return "primary"
    if cl in ("imbuement", "curse", "corruption", "macabre", "corpse", "potency", "focus"):
        return "setup"
    if cl in ("defensive", "brawling", "subterfuge", "aura", "valor"):
        return "buff"
    if cl in ("conjuration", "companion", "summoning"):
        return "summon"
    if cl in ("agility", "mobility"):
        return "mobility"
    if cl in ("basic", "minor destruction"):
        return "builder"
    return "primary"


def _tag_for_role(skill_name: str, role: str, lang: str, combo_points: bool = False) -> str:
    low = skill_name.strip().lower()
    is_tr = lang == "tr"
    if role == "buff":
        if low == "concealment":
            return "Kritik Hazırlık" if is_tr else "Crit Setup"
        return "Aktif Tut" if is_tr else "Keep Up"
    if role == "summon":
        return "Çağır" if is_tr else "Summon"
    if role == "setup":
        if "imbuement" in low:
            return "İmbue Et" if is_tr else "Imbue First"
        if low in ("corpse tendrils", "vortex", "steel grasp"):
            return "Topla / Vuln" if is_tr else "Pull / Vuln"
        return "Debuff" if is_tr else "Setup"
    if role == "builder":
        if combo_points:
            return "×3 Kombo" if is_tr else "×3 Combo"
        return "Kaynak" if is_tr else "Resource"
    if role == "primary":
        if low in _CHANNEL_SKILLS:
            return "Basılı Tut" if is_tr else "Hold / Spin"
        return "Ana Hasar" if is_tr else "Main DPS"
    if role == "burst":
        return "Boss / Elit" if is_tr else "Elite / Boss"
    if role == "mobility":
        if low in ("flame shield", "iron skin", "blood mist"):
            return "Acil Savunma" if is_tr else "Emergency"
        return "Hareket" if is_tr else "Mobility"
    return ""


def _has_combo_points(build: BuildProfile) -> bool:
    spec = build.specialization
    if spec is not None:
        for ch in spec.choices:
            if "combo point" in ch.name.lower():
                return True
    if build.skills and build.skills.class_mechanic:
        raw = str(build.skills.class_mechanic).lower()
        if "combo point" in raw:
            return True
    return False


def _filter_guide_tips(
    rotation_notes: list[str],
    active_names: list[str],
    all_build_skills: set[str],
    is_partial: bool,
    current_level: int | None = None,
) -> list[str]:
    if not rotation_notes:
        return []
    if not is_partial:
        return list(rotation_notes[:3])

    unlocked_low = {s.lower() for s in active_names}
    locked_low = {s.lower() for s in all_build_skills if s.lower() not in unlocked_low}
    matched: list[str] = []
    for tip in rotation_notes:
        tlow = tip.lower()
        if current_level is not None:
            lvl_reqs = [int(m) for m in re.findall(r"\blevel\s+(\d+)\b", tlow)]
            if any(req > current_level for req in lvl_reqs):
                continue
        mentions_unlocked = any(
            re.search(r"\b" + re.escape(sk) + r"\b", tlow) for sk in unlocked_low if len(sk) >= 4
        )
        mentions_locked = any(
            re.search(r"\b" + re.escape(sk) + r"\b", tlow) for sk in locked_low if len(sk) >= 4
        )
        if mentions_unlocked and not mentions_locked:
            matched.append(tip)
        if len(matched) >= 2:
            break
    return matched


def _build_synergy_tip(
    build: BuildProfile,
    active_names: list[str],
    roles: dict[str, str],
    unlocked_upgrades: dict[str, set[str]],
    combo_points: bool,
    lang: str,
) -> str:
    is_tr = lang == "tr"
    low_set = {s.lower() for s in active_names}
    low_map = {s.lower(): s for s in active_names}
    up_low: dict[str, set[str]] = {
        k.lower(): {u.lower() for u in v} for k, v in unlocked_upgrades.items()
    }

    # --- 1. Dance of Knives Rogue tailored combos ---
    if "dance of knives" in low_set:
        imbues = [low_map[k] for k in ("poison imbuement", "shadow imbuement", "cold imbuement") if k in low_set]
        has_conceal = "concealment" in low_set
        has_shroud = "dark shroud" in low_set
        has_clone = "shadow clone" in low_set
        has_blade = "blade shift" in low_set
        dok_ups = up_low.get("dance of knives", set())
        has_star_shards = any("star shard" in u for u in dok_ups)
        has_pierce = any("pierce" in u for u in dok_ups)

        if imbues or has_conceal:
            prep = []
            if has_shroud:
                prep.append(low_map["dark shroud"])
            if combo_points and has_blade:
                prep.append(f"{low_map['blade shift']} ×3")
            if has_conceal:
                prep.append(low_map["concealment"])
            if imbues:
                prep.append(imbues[0])
            prep_str = " → ".join(prep)
            extra = ""
            if has_star_shards:
                extra = (
                    " Star Shards açıldığı için İmbue tüm ekrana yayılır."
                    if is_tr
                    else " With Star Shards unlocked, your Imbuement spreads screen-wide."
                )
            elif has_pierce:
                extra = (
                    " Pierce and Size ile kalabalık gruplarda alan hasarı katlanır."
                    if is_tr
                    else " Pierce and Size multiplies your AoE clear through packs."
                )
            if is_tr:
                return f"Dance of Knives'a basılı tutmadan ÖNCE {prep_str} kullan ki hasar ve etkiler kesintisiz taşınsın.{extra}"
            return f"Activate {prep_str} BEFORE holding Dance of Knives so the channel carries all buffs.{extra}"

        if has_blade:
            if is_tr:
                return "Enerji ve hareket hızı için önce Blade Shift ile vur, ardından Dance of Knives'a basılı tutup düşmanların içinden dönerek geç."
            return "Weave Blade Shift to build Energy & Movement Speed, then hold Dance of Knives and spin through packs."

        if has_clone:
            if is_tr:
                return "Gruplarda Dance of Knives ile kesintisiz dön; Elit ve Bosslarda Unstoppable ve ekstra hasar için Shadow Clone aç."
            return "Channel Dance of Knives through packs and pop Shadow Clone on Elites & Bosses for Unstoppable burst."

    # --- 2. Whirlwind / Shout Barbarian ---
    if "whirlwind" in low_set:
        shouts = [low_map[k] for k in ("rallying cry", "war cry", "challenging shout") if k in low_set]
        builders_here = [s for s in active_names if roles.get(s) == "builder"]
        if shouts:
            s_str = " + ".join(shouts)
            if builders_here:
                if is_tr:
                    return f"Önce {s_str} ile Buff ve Fury aç, sonra kesintisiz Whirlwind dön; Fury azalırsa {builders_here[0]} ile tamamla."
                return f"Pop {s_str} for buffs & Fury, then continuously spin with Whirlwind; weave {builders_here[0]} when Fury dips."
            if is_tr:
                return f"Önce {s_str} ile Buff ve Fury aç, sonra kesintisiz Whirlwind dön; süre dolmadan tekrar yenile."
            return f"Pop {s_str} for buffs & Fury, then continuously spin with Whirlwind and refresh shouts before they expire."
        if is_tr:
            return "Önce temel saldırıyla Fury doldur, ardından hareket ederek Whirlwind ile grupları temizle."
        return "Build Fury with your Basic skill, then hold Whirlwind while moving in tight circles through packs."

    # --- 3. Hydra / Conjuration Sorcerer ---
    if "hydra" in low_set:
        spenders = [s for s in active_names if roles.get(s) == "primary"]
        if spenders:
            if is_tr:
                return f"Önce Hydra'ları sahaya indir, ardından Mana harcayıp ek çağrılar tetiklemek için {spenders[0]} spamla."
            return f"Drop your Hydras first, then spam {spenders[0]} to spend Mana and trigger extra Enchantment/CDR procs."
        if is_tr:
            return "Hydra'ları her zaman aktif tut ve savunma bariyerlerini düşmeden yenile."
        return "Keep maximum Hydras active on the field and refresh your defensive barriers on cooldown."

    # --- 4. Minion / Corpse Tendrils Necromancer ---
    if "corpse tendrils" in low_set:
        curses = [low_map[k] for k in ("decrepify", "iron maiden") if k in low_set]
        if curses:
            if is_tr:
                return f"Savaşı {curses[0]} lanetiyle aç, Corpse Tendrils ile düşmanları toplayıp Vulnerable uygula, sonra ana hasar/Ultimate'i bas."
            return f"Apply {curses[0]} first, pull & apply Vulnerable with Corpse Tendrils, then unleash your main damage & Ultimate."
        if is_tr:
            return "Önce Corpse Tendrils ile düşmanları bir noktada topla (Kritik + Vulnerable), ardından ana hasar yeteneklerini kullan."
        return "Open with Corpse Tendrils to group enemies and apply Vulnerable + Crit, then unload your main damage."

    # --- 5. Spiritborn Buff-Stacking ---
    sb_buffs = [low_map[k] for k in ("ravager", "scourge", "toxic skin", "armored hide") if k in low_set]
    if sb_buffs and any(roles.get(s) == "primary" for s in active_names):
        prim = next(s for s in active_names if roles.get(s) == "primary")
        b_str = ", ".join(sb_buffs[:3])
        if is_tr:
            return f"{b_str} güçlendirmelerini sürekli aktif tut ve grupları {prim} ile erit."
        return f"Keep {b_str} active at all times, then shred packs with {prim}."

    # --- 6. Generic Smart Combo Advice (all classes & partial leveling levels) ---
    primaries = [s for s in active_names if roles.get(s) == "primary"]
    builders = [s for s in active_names if roles.get(s) == "builder"]
    setups = [s for s in active_names if roles.get(s) == "setup"]
    buffs = [s for s in active_names if roles.get(s) == "buff"]
    summons = [s for s in active_names if roles.get(s) == "summon"]
    bursts = [s for s in active_names if roles.get(s) == "burst"]

    if not active_names:
        return ""
    if len(active_names) == 1:
        sk = active_names[0]
        if is_tr:
            return f"Şu an yalnızca {sk} açık — yeni yetenek açılana kadar hareket ederek {sk} ile temizle."
        return f"Only {sk} is unlocked so far — weave {sk} while moving until your next core skill unlocks."

    if combo_points and builders and primaries:
        if is_tr:
            return f"Combo Points için {builders[0]} ile 3 yük biriktir, ardından güçlendirilmiş {primaries[0]} ile patlat."
        return f"Stack 3 Combo Points with {builders[0]}, then unleash empowered {primaries[0]} for maximum burst."

    if setups and primaries:
        if is_tr:
            return f"Ana hasarından ({primaries[0]}) önce {setups[0]} kullanarak düşmanları zayıflat / güçlendir."
        return f"Trigger {setups[0]} before casting {primaries[0]} so your main hits benefit from the setup."

    if buffs and primaries:
        if is_tr:
            return f"Savaşa girerken {buffs[0]} buff'ını aç, ardından {primaries[0]} ile odaklan."
        return f"Activate {buffs[0]} before engaging, then focus your damage with {primaries[0]}."

    if summons and primaries:
        if is_tr:
            return f"Önce {summons[0]} aktif olsun, ardından {primaries[0]} ile hasarı destekle."
        return f"Maintain {summons[0]} first, then weave {primaries[0]} for continuous DPS."

    if builders and primaries:
        if is_tr:
            return f"{builders[0]} ile kaynak doldurup {primaries[0]} harcayarak düzenli döngü kur."
        return f"Generate resource with {builders[0]} and spend it on {primaries[0]} in a smooth loop."

    if bursts and primaries:
        if is_tr:
            return f"Normal grupları {primaries[0]} ile temizle; Elit ve Bosslarda {bursts[0]} aç."
        return f"Clear packs with {primaries[0]} and save {bursts[0]} for Elites & Bosses."

    chain_preview = " → ".join(active_names[:3])
    if is_tr:
        return f"Mevcut yeteneklerinle en verimli döngü: {chain_preview}."
    return f"Best combat loop with your current skills: {chain_preview}."


def recommend_skill_combo(
    build: BuildProfile,
    unlocked_skills: set[str] | None = None,
    unlocked_upgrades: dict[str, set[str]] | None = None,
    next_unlock_hint: tuple[str, str] | None = None,
    current_level: int | None = None,
    lang: str = "en",
) -> SkillComboRecommendation | None:
    """Compute the best combat skill combo for the player's currently unlocked skills (or full bar)."""
    if build.skills is None:
        return None
    skills = build.skills
    bar_keys = ["Sol", "Sağ", "1", "2", "3", "4"] if lang == "tr" else ["LMB", "RMB", "1", "2", "3", "4"]

    # Map skill name (lower) -> keybind from Action Bar
    keybind_map: dict[str, str] = {}
    for idx, sk in enumerate(skills.skill_bar[:6]):
        keybind_map[sk.strip().lower()] = bar_keys[idx] if idx < len(bar_keys) else str(idx + 1)

    # Map skill name (lower) -> cluster & canonical name
    cluster_map: dict[str, str] = {}
    canon_map: dict[str, str] = {}
    all_active_allocs: list[SkillAllocation] = []
    for alloc in skills.allocations:
        low = alloc.name.strip().lower()
        cluster_map[low] = alloc.cluster
        canon_map[low] = alloc.name
        if alloc.kind == "active":
            all_active_allocs.append(alloc)
    for sk in skills.skill_bar:
        low = sk.strip().lower()
        canon_map.setdefault(low, sk)

    # Determine full active skill set (prefer skill_bar, fallback to active allocations)
    full_bar_names: list[str] = list(skills.skill_bar[:6])
    if not full_bar_names:
        full_bar_names = [a.name for a in all_active_allocs[:6]]
    total_bar_count = len(full_bar_names)
    all_known_skills = {s.lower() for s in full_bar_names} | {a.name.lower() for a in all_active_allocs}

    # Resolve which active skills are currently available
    is_partial = False
    active_names: list[str] = []
    if unlocked_skills is not None and len(unlocked_skills) > 0:
        seen_low: set[str] = set()
        # Preserve skill_bar order first, then any early leveling active (e.g. Blade Shift)
        unlocked_low = {s.strip().lower() for s in unlocked_skills if s.strip()}
        for sk in full_bar_names:
            sl = sk.lower()
            if sl in unlocked_low and sl not in seen_low:
                active_names.append(sk)
                seen_low.add(sl)
        for raw_sk in sorted(unlocked_skills):
            sl = raw_sk.strip().lower()
            if sl not in seen_low:
                active_names.append(canon_map.get(sl, raw_sk.strip()))
                seen_low.add(sl)
        # Check if user has unlocked fewer than the full action bar (or still missing bar skills)
        bar_low = {s.lower() for s in full_bar_names}
        is_partial = bool(bar_low) and not bar_low.issubset(seen_low)
    else:
        active_names = list(full_bar_names)

    if not active_names:
        return None

    combo_points = _has_combo_points(build) and (current_level is None or current_level >= 15)
    roles: dict[str, str] = {
        sk: _classify_skill_role(sk, cluster_map.get(sk.lower(), "")) for sk in active_names
    }

    # If NO primary DPS skill is unlocked yet, promote a builder or summon to primary so combo has a finisher
    if not any(r == "primary" for r in roles.values()):
        for sk in active_names:
            if roles[sk] == "summon":
                roles[sk] = "primary"
                break
        else:
            for sk in active_names:
                if roles[sk] == "builder":
                    roles[sk] = "primary"
                    break

    def _make_step(sk: str, role: str) -> ComboStep:
        return ComboStep(
            skill=sk,
            keybind=keybind_map.get(sk.lower()),
            role=role,
            tag=_tag_for_role(sk, role, lang=lang, combo_points=combo_points),
        )

    buffs = [_make_step(s, "buff") for s in active_names if roles[s] == "buff"]
    summons = [_make_step(s, "summon") for s in active_names if roles[s] == "summon"]
    builders = [_make_step(s, "builder") for s in active_names if roles[s] == "builder"]
    setups = [_make_step(s, "setup") for s in active_names if roles[s] == "setup"]
    primaries = [_make_step(s, "primary") for s in active_names if roles[s] == "primary"]
    bursts = [_make_step(s, "burst") for s in active_names if roles[s] == "burst"]
    mobilities = [_make_step(s, "mobility") for s in active_names if roles[s] == "mobility"]

    # Order buffs so defensive upkeep (Dark Shroud / Ice Armor / Rallying Cry) comes before Concealment,
    # and Concealment (Crit/Stealth setup) lands right alongside Imbuements just before Primary DPS!
    regular_buffs = [st for st in buffs if st.skill.lower() != "concealment"]
    conceal_buffs = [st for st in buffs if st.skill.lower() == "concealment"]

    # Order main combat combo chain:
    # 1. Pre-buffs -> 2. Summons -> 3. Resource / Combo Builders -> 4. Concealment + Setup/Imbue -> 5. Primary DPS
    combo_steps: list[ComboStep] = []
    combo_steps.extend(regular_buffs)
    combo_steps.extend(summons)
    combo_steps.extend(builders)
    combo_steps.extend(conceal_buffs)
    combo_steps.extend(setups)
    combo_steps.extend(primaries)

    # If user ONLY has mobility/burst skills unlocked (edge case), include them in main chain
    if not combo_steps:
        combo_steps.extend(bursts)
        combo_steps.extend(mobilities)

    synergy_tip = _build_synergy_tip(
        build=build,
        active_names=active_names,
        roles=roles,
        unlocked_upgrades=unlocked_upgrades or {},
        combo_points=combo_points,
        lang=lang,
    )

    guide_tips = _filter_guide_tips(
        rotation_notes=skills.rotation,
        active_names=active_names,
        all_build_skills=all_known_skills,
        is_partial=is_partial,
        current_level=current_level,
    )

    next_text = ""
    if is_partial and next_unlock_hint is not None:
        nxt_skill, nxt_lvl = next_unlock_hint
        if lang == "tr":
            next_text = f"Sıradaki kombo parçası: {nxt_skill} ({nxt_lvl})"
        else:
            next_text = f"Next combo unlock: {nxt_skill} ({nxt_lvl})"

    unlocked_bar_count = sum(1 for sk in full_bar_names if sk.lower() in {s.lower() for s in active_names})
    return SkillComboRecommendation(
        is_partial=is_partial,
        unlocked_count=unlocked_bar_count if is_partial else len(active_names),
        total_bar_count=max(total_bar_count, len(active_names)),
        current_skills=active_names,
        combo_steps=combo_steps,
        boss_burst=bursts,
        reactive_skills=mobilities,
        synergy_tip=synergy_tip,
        guide_tips=guide_tips,
        next_unlock_text=next_text,
    )
