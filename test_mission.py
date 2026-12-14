#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone mission engine example.

Author: Maria Nolle
"""
from mission_engine import SpacecraftMission

# INITIALIZE MISSION
mission = SpacecraftMission(
    propellant_system="Hydrolox",
    total_volume=2.874,
    fuel_volume_fraction=None,
    fill_fraction=0.8,
    duration_days=30,
    power_budget=500.0,
    environment="Constant"
)
print("INITIAL MISSION CONFIGURATION")
print("-" * 50)
print(f"Fuel tank volume: " f"{mission.fuel.volume:.3f} m³")
print(f"Oxidizer tank volume: " f"{mission.oxidizer.volume:.3f} m³")
print(f"Fuel volume allocation: " f"{mission.fuel_volume_fraction * 100:.2f}%")
print(f"Initial fuel mass: " f"{mission.fuel.m_liquid:.2f} kg")
print(f"Initial oxidizer mass: " f"{mission.oxidizer.m_liquid:.2f} kg")
print(f"Initial mixture ratio: " f"{mission.mixture_ratio_current():.3f}")
print(f"Initial usable propellant: " f"{mission.usable_propellant():.2f} kg")
print(f"Fuel heat leakage: " f"{mission.fuel.Q_baseline:.3f} W")
print(f"Oxidizer heat leakage: " f"{mission.oxidizer.Q_baseline:.3f} W")
print(f"Recommended fuel power allocation: " f"{100 * mission.recommended_power_fraction():.2f}%")
# SIMULATE FIRST 10 DAYS
mission.advance(days=10, fuel_power_fraction=0.5)
print("\nDAY 10 RESULTS")
print("-" * 50)
for key, value in mission.summary().items():
    print(f"{key}: {value}")
# CHANGE POWER ALLOCATION MID-MISSION
mission.advance(days=10, fuel_power_fraction=0.9)
print("\nDAY 20 RESULTS")
print("-" * 50)
for key, value in mission.summary().items():
    print(f"{key}: {value}")
# AUTOMATIC ALLOCATION
mission.advance(days=10, fuel_power_fraction=0.5, automatic=True)
print("\nFINAL MISSION RESULTS")
print("-" * 50)
for key, value in mission.summary().items():
    print(f"{key}: {value}")
