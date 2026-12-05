"""Deduce que recurso es cada grafico de los mapas (gfxId): el juego no lo dice, pero si dice que recursos
se cosechan en cada subzona. Se cruzan las subzonas donde aparece cada grafico con las de cada recurso."""
from collections import defaultdict

MIN_USES = 5            # graficos con menos apariciones no dan informacion fiable
MIN_PRECISION = 0.5     # candidatos por debajo no se consideran
PRIMARY_PRECISION = 0.8
SURE = 0.95             # precision y cobertura para confianza «alta» (o «pez»)
VARIANT_MARGIN = 0.1    # una variante debe ganar al segundo candidato por este F1
FISHING_ZONE_USES = 20
FISH_GFX_HINT = (1018, 1021, 1839)   # graficos de agua de pesca vistos en la exploracion
FAMILY_GAP = 10         # los graficos de un mismo tipo de sitio de pesca tienen ids seguidos


def _pairs(gfx_subs, res_subs):
    """(f1, precision, cobertura, gfx, recurso, apariciones) de cada candidato plausible."""
    out = []
    for g, subs in gfx_subs.items():
        total = sum(subs.values())
        if total < MIN_USES:
            continue
        for r, rsubs in res_subs.items():
            prec = sum(c for s, c in subs.items() if s in rsubs) / total
            if prec < MIN_PRECISION:
                continue
            rec = len(set(subs) & rsubs) / len(rsubs)
            out.append((2 * prec * rec / (prec + rec), prec, rec, g, r, total))
    # a igual F1 gana el grafico mas frecuente: es el que mejor representa al recurso
    out.sort(key=lambda p: (-p[0], -p[5], p[3], p[4]))
    return out


def asignar(gfx_subs, res_subs, job_of, fish_gfx_hint=FISH_GFX_HINT):
    """({gfx: (recurso, confianza)}, gfx de «Zona de pesca», oficio de pescador).
    Confianza: "alta", "media", "variante" (otro grafico de un recurso ya asignado) o "pez"."""
    pairs = _pairs(gfx_subs, res_subs)
    hinted = [job_of[r] for _, _, _, g, r, _ in pairs if g in fish_gfx_hint]
    fish_job = max(set(hinted), key=hinted.count) if hinted else None

    assign, primary = {}, set()
    for f1, prec, rec, g, r, _ in pairs:
        if g in assign or r in primary or job_of[r] == fish_job or prec < PRIMARY_PRECISION:
            continue
        assign[g] = (r, "alta" if prec >= SURE and rec >= SURE else "media")
        primary.add(r)

    by_gfx = defaultdict(list)
    for f1, prec, rec, g, r, _ in pairs:
        by_gfx[g].append((f1, prec, rec, r))
    zone = set()
    for g, cands in by_gfx.items():
        if g in assign:
            continue
        f1, prec, rec, r = cands[0]
        second = cands[1][0] if len(cands) > 1 else 0
        if job_of[r] == fish_job:
            if prec >= SURE and rec >= SURE:
                assign[g] = (r, "pez")
            elif sum(gfx_subs[g].values()) >= FISHING_ZONE_USES:
                zone.add(g)
        elif prec >= SURE and f1 - second >= VARIANT_MARGIN and len(gfx_subs[g]) >= 2:
            assign[g] = (r, "variante")
    zone |= _fishing_family(gfx_subs, res_subs, job_of, fish_job, assign, zone, by_gfx)
    return assign, zone, fish_job


def _fishing_family(gfx_subs, res_subs, job_of, fish_job, assign, zone, by_gfx):
    """Graficos poco frecuentes junto a graficos de pesca ya conocidos: con pocas apariciones la estadistica
    no basta, pero si su mejor candidato es un pez (o solo salen donde hay peces) son la misma familia."""
    known = zone | {g for g, (_, conf) in assign.items() if conf == "pez"}
    fish_subs = set().union(*(s for r, s in res_subs.items() if job_of.get(r) == fish_job)) if fish_job else set()
    found = set()
    for g, subs in gfx_subs.items():
        if g in assign or g in zone or not any(abs(g - k) <= FAMILY_GAP for k in known):
            continue
        if g in by_gfx:
            _, prec, _, r = by_gfx[g][0]
            if job_of[r] == fish_job and prec >= PRIMARY_PRECISION:
                found.add(g)
        elif sum(subs.values()) < MIN_USES and set(subs) <= fish_subs:
            found.add(g)
    return found
