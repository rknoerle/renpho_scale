"""Body-metric estimation from weight, impedance and user profile.

When a bioimpedance (resistance) reading is available, body fat is
computed with the `renpho-escs20m` library's `calculate_body_fat` (an
approximation of Renpho's own on-device algorithm) and the remaining
metrics are derived with the library's `BodyMetrics` class, which uses
the same linear regressions as the Renpho app.

Without impedance the values fall back to the classic BIA estimates
(Deurenberg body fat, Mifflin-St Jeor BMR).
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


def _deurenberg_metrics(weight_kg: float, profile: UserProfile) -> BodyMetrics:
    """Classic BMI-based estimates (no impedance available)."""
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


def _visceral_fat_estimate(bmi: float, profile: UserProfile) -> int:
    """Visceral fat estimate (the library does not derive one)."""
    if profile.sex == "male":
        vf = 1.0 + (bmi - 18.5) * 0.55 + profile.age * 0.03
    else:
        vf = 1.0 + (bmi - 18.5) * 0.55 + profile.age * 0.02
    return int(max(1.0, min(30.0, round(vf))))


def compute_metrics(
    weight_kg: float,
    profile: UserProfile,
    impedance: int | None = None,
) -> BodyMetrics:
    """Compute body composition metrics for one measurement.

    With an impedance reading the renpho-escs20m formulas are used
    (matching the Renpho app closely); otherwise Deurenberg/Mifflin-St
    Jeor estimates.
    """
    if impedance:
        try:
            from renpho_escs20m import BodyMetrics as LibMetrics, Sex, calculate_body_fat
        except ImportError:
            return _deurenberg_metrics(weight_kg, profile)

        sex = Sex.Female if profile.sex == "female" else Sex.Male
        height_m = int(profile.height_cm) / 100.0
        try:
            body_fat = calculate_body_fat(
                weight_kg,
                height_m,
                profile.age,
                sex,
                int(impedance),
                algorithm=0x03,
                athlete=bool(profile.athlete),
            )
            metrics = LibMetrics(
                weight_kg=weight_kg,
                height_m=height_m,
                age=profile.age,
                sex=sex,
                body_fat_percentage=body_fat,
            )
            return BodyMetrics(
                bmi=metrics.body_mass_index,
                body_fat_pct=metrics.body_fat_percentage,
                fat_mass_kg=round(
                    weight_kg * (100.0 - body_fat) / 100.0, 1
                ),
                lean_mass_kg=metrics.fat_free_mass,
                body_water_pct=metrics.body_water_percentage,
                muscle_mass_kg=metrics.muscle_mass,
                bone_mass_kg=metrics.bone_mass,
                visceral_fat_level=_visceral_fat_estimate(
                    metrics.body_mass_index, profile
                ),
                bmr_kcal=metrics.basal_metabolic_rate,
                protein_pct=metrics.protein_percentage,
            )
        except Exception:  # noqa: BLE001 - fall back to estimates
            pass
    return _deurenberg_metrics(weight_kg, profile)
