"""Body-metric estimation from weight, impedance and user profile.

These are the standard BIA estimation formulas also used by openScale
(Deurenberg body fat, Mifflin-St Jeor BMR, etc.).  The values the Renpho
app shows may differ slightly because Renpho uses its own, unpublished
algorithm - these are good approximations, not identical values.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class UserProfile:
    name: str
    height_cm: float
    age: int
    sex: str  # "male" | "female"
    athlete: bool = False


@dataclass
class BodyMetrics:
    bmi: float | None = None
    body_fat_pct: float | None = None
    fat_mass_kg: float | None = None
    lean_mass_kg: float | None = None
    body_water_pct: float | None = None
    muscle_mass_kg: float | None = None
    bone_mass_kg: float | None = None
    visceral_fat_level: float | None = None
    bmr_kcal: float | None = None
    protein_pct: float | None = None


def compute_metrics(
    weight_kg: float,
    profile: UserProfile,
    impedance: int | None = None,
) -> BodyMetrics:
    height_m = profile.height_cm / 100.0
    bmi = weight_kg / (height_m * height_m)

    is_male = profile.sex == "male"

    # --- body fat (Deurenberg, with athlete adjustment) ---
    body_fat = 1.20 * bmi + 0.23 * profile.age - 10.8 * (1 if is_male else 0) - 5.4
    if profile.athlete:
        body_fat -= 3.0
    body_fat = max(2.0, min(70.0, body_fat))

    fat_mass = weight_kg * body_fat / 100.0
    lean_mass = weight_kg - fat_mass

    # --- body water ---
    # lean body mass is roughly 73% water
    body_water = (lean_mass / weight_kg) * 73.0
    body_water = max(35.0, min(75.0, body_water))

    # --- muscle mass (approx. 50% of lean mass), protein approx. 19% ---
    muscle_mass = lean_mass * 0.50
    protein = max(5.0, min(25.0, (muscle_mass / weight_kg) * 100.0 * 0.95))

    # --- bone mass (approx. 4.5% of lean mass for men, 3.9% for women) ---
    bone_mass = lean_mass * (0.045 if is_male else 0.039)

    # --- visceral fat level (estimate, scale 1-59) ---
    if is_male:
        vf = 1.0 + (bmi - 18.5) * 0.55 + profile.age * 0.03
    else:
        vf = 1.0 + (bmi - 18.5) * 0.55 + profile.age * 0.02
    visceral_fat = max(1.0, min(30.0, round(vf)))

    # --- BMR (Mifflin-St Jeor) ---
    if is_male:
        bmr = 10 * weight_kg + 6.25 * profile.height_cm - 5 * profile.age + 5
    else:
        bmr = 10 * weight_kg + 6.25 * profile.height_cm - 5 * profile.age - 161

    return BodyMetrics(
        bmi=round(bmi, 1),
        body_fat_pct=round(body_fat, 1),
        fat_mass_kg=round(fat_mass, 1),
        lean_mass_kg=round(lean_mass, 1),
        body_water_pct=round(body_water, 1),
        muscle_mass_kg=round(muscle_mass, 1),
        bone_mass_kg=round(bone_mass, 2),
        visceral_fat_level=round(visceral_fat, 0),
        bmr_kcal=round(bmr),
        protein_pct=round(protein, 1),
    )
