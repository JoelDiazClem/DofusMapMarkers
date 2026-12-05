import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import deduccion as D

RES_SUBS = {100: {1, 2}, 101: {3}, 200: {4, 5}, 201: {6}}
JOB_OF = {100: 2, 101: 2, 200: 36, 201: 36}
GFX = {10: Counter({1: 5, 2: 5}), 11: Counter({3: 9, 1: 1}), 12: Counter({1: 3, 2: 3}), 13: Counter({1: 4}),
       1018: Counter({4: 10, 5: 10}), 1021: Counter({4: 15, 5: 5, 6: 5})}


def run():
    return D.asignar(GFX, RES_SUBS, JOB_OF)


def test_primary_high():
    assert run()[0][10] == (100, "alta")


def test_primary_medium():
    assert run()[0][11] == (101, "media")


def test_variant_of_an_assigned_resource():
    assert run()[0][12] == (100, "variante")


def test_fish_and_fishing_zone():
    assign, zone, fish_job = run()
    assert assign[1018] == (200, "pez")
    assert zone == {1021} and 1021 not in assign
    assert fish_job == 36


def test_rare_gfx_ignored():
    assign, zone, _ = run()
    assert 13 not in assign and 13 not in zone


def test_fishing_family_neighbours_become_fishing_zone():
    gfx = {**GFX, 1030: Counter({4: 9}),            # vecino de 1021, pocas apariciones, el mejor candidato es un pez
           1025: Counter({4: 4}),                   # vecino raro (<5) y solo en subzonas con peces
           1026: Counter({1: 3}),                   # vecino raro pero en una subzona sin peces
           2000: Counter({4: 9})}                   # lejos de cualquier gráfico de pesca conocido
    _, zone, _ = D.asignar(gfx, RES_SUBS, JOB_OF)
    assert {1030, 1025} <= zone
    assert 1026 not in zone and 2000 not in zone
