"use client";

// Field Registration Form Component (SRS Section 4.4)
// Multi-step form with all 5 screens, mobile-first design, tap-friendly option cards,
// step validation, growth stage calculation, and in-memory saving.

import { useState, useEffect } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { formatDate, formatNumber } from "../lib/format";
import { FieldFormData, FieldCreateData } from "../lib/types";
import { getFarmer } from "../lib/auth";
import {
  areaUnitOptions,
  cropOptions,
  initialFieldFormData,
  irrigationMethodOptions,
  pumpHpOptions,
  soilTypeOptions,
  waterSourceOptions,
} from "../lib/sampleData";
import { createField } from "../lib/api";
import { translateOptionValue } from "../lib/optionLabels";
import { AlertIcon, CheckIcon, HelpCircleIcon, ZapIcon, MapPinIcon } from "./icons";
import LocationPicker from "./LocationPicker";
import SensorKeyPanel from "./SensorKeyPanel";

// Helper: Calculate crop growth stage based on sowing date
function calculateGrowthStage(sowingDate: string, notSownYet: boolean): string {
  if (notSownYet || !sowingDate) {
    return "Not sown yet (Planning stage)";
  }
  const sowing = new Date(sowingDate);
  const today = new Date();
  const diffTime = today.getTime() - sowing.getTime();
  const diffDays = Math.floor(diffTime / (1000 * 60 * 60 * 24));

  if (diffDays < 0) {
    return "Scheduled for future sowing";
  } else if (diffDays <= 20) {
    return "Initial Stage (Germination & Seedling)";
  } else if (diffDays <= 50) {
    return "Vegetative Stage (Active Foliage)";
  } else {
    return "Mid-Season / Flowering Stage";
  }
}

// Helper: Extract latitude and longitude from location string, or fallback to farm default
function parseCoordinates(locationStr: string): { latitude: number; longitude: number } {
  // If the location string contains coordinates like "(13.0827° N, 77.5877° E)", extract them
  const match = locationStr.match(/(\d+\.\d+)[^\d]+(\d+\.\d+)/);
  if (match) {
    const lat = parseFloat(match[1]);
    const lon = parseFloat(match[2]);
    if (!isNaN(lat) && !isNaN(lon)) {
      return { latitude: lat, longitude: lon };
    }
  }
  // Fixed default coordinate for Karnataka farm region (Hebballi: 13.0827° N, 77.5877° E)
  return { latitude: 13.0827, longitude: 77.5877 };
}

// Helper: Map UI water source label to backend allowed values ("Borewell" | "Canal" | "Tank" | "Rain-fed")
function mapWaterSource(src: string): string {
  if (src.includes("Rain-fed")) return "Rain-fed";
  if (src.includes("Tank")) return "Tank";
  if (src.includes("Canal")) return "Canal";
  if (src.includes("Borewell")) return "Borewell";
  return src;
}

export default function FieldRegistrationForm() {
  const locale = useLocale();
  const t = useTranslations("fieldForm");
  const tRoot = useTranslations();

  const stepConfig = [
    { step: 1, title: t("steps.step1"), shortTitle: t("steps.step1Short"), icon: "📍" },
    { step: 2, title: t("steps.step2"), shortTitle: t("steps.step2Short"), icon: "🌾" },
    { step: 3, title: t("steps.step3"), shortTitle: t("steps.step3Short"), icon: "🌱" },
    { step: 4, title: t("steps.step4"), shortTitle: t("steps.step4Short"), icon: "📡" },
    { step: 5, title: t("steps.step5"), shortTitle: t("steps.step5Short"), icon: "📋" },
  ];

  // Current active step (1 to 5)
  const [currentStep, setCurrentStep] = useState<number>(1);

  // Form state holding all data across all 5 steps
  const [formData, setFormData] = useState<FieldFormData>(initialFieldFormData);

  // Validation error message for the current step
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Loading state while saving to FastAPI backend
  const [isSaving, setIsSaving] = useState<boolean>(false);

  // Server error message if save fails
  const [saveError, setSaveError] = useState<string | null>(null);

  // State to display the post-save success screen
  const [isSaved, setIsSaved] = useState<boolean>(false);

  // Temporary in-memory sensor key returned upon registration (never persisted or logged)
  const [pendingSensorKey, setPendingSensorKey] = useState<string | null>(null);

  // Read authenticated farmer profile on mount
  useEffect(() => {
    const farmer = getFarmer();
    if (farmer?.farmer_id) {
      setFormData((prev) => ({ ...prev, farmerId: farmer.farmer_id }));
    }
  }, []);

  // Helper to update specific form fields
  const updateField = <K extends keyof FieldFormData>(
    field: K,
    value: FieldFormData[K]
  ) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
    if (errorMessage) {
      setErrorMessage(null);
    }
  };

  // --- Step Validations ---

  // Screen 1: Field basics
  const validateScreen1 = (): boolean => {
    if (
      !formData.location.trim() ||
      formData.latitude === null ||
      formData.latitude === undefined ||
      formData.longitude === null ||
      formData.longitude === undefined
    ) {
      setErrorMessage(t("errors.locationRequired"));
      return false;
    }
    if (formData.areaSize === "" || Number(formData.areaSize) <= 0) {
      setErrorMessage(t("errors.areaRequired"));
      return false;
    }
    return true;
  };

  // Screen 2: Crop
  const validateScreen2 = (): boolean => {
    if (!formData.cropName) {
      setErrorMessage(t("errors.cropRequired"));
      return false;
    }
    if (!formData.sowingDate && !formData.notSownYet) {
      setErrorMessage(t("errors.sowingDateRequired"));
      return false;
    }
    return true;
  };

  // Screen 3: Soil and water
  const validateScreen3 = (): boolean => {
    if (!formData.soilType) {
      setErrorMessage(t("errors.soilTypeRequired"));
      return false;
    }
    if (!formData.waterSource) {
      setErrorMessage(t("errors.waterSourceRequired"));
      return false;
    }
    if (!formData.irrigationMethod) {
      setErrorMessage(t("errors.irrigationMethodRequired"));
      return false;
    }
    // If a flow is typed, it must be above 0, with a plain error message
    if (formData.pumpFlowRate !== "" && !formData.pumpFlowRateUnknown) {
      const flowNum = Number(formData.pumpFlowRate);
      if (isNaN(flowNum) || flowNum <= 0) {
        setErrorMessage(t("errors.pumpFlowInvalid"));
        return false;
      }
    }
    // If horsepower is selected, it must be greater than 0 and at most 50
    if (formData.pumpHp !== "" && formData.pumpHp !== undefined && !formData.pumpHpUnknown) {
      const hpNum = Number(formData.pumpHp);
      if (isNaN(hpNum) || hpNum <= 0 || hpNum > 50) {
        setErrorMessage(t("errors.pumpHpInvalid"));
        return false;
      }
    }
    return true;
  };

  // Screen 4: Sensor device
  const validateScreen4 = (): boolean => {
    if (formData.hasSensor === null) {
      setErrorMessage(t("errors.hasSensorRequired"));
      return false;
    }
    if (formData.hasSensor === true && !formData.deviceId.trim()) {
      setErrorMessage(t("errors.deviceIdRequired"));
      return false;
    }
    return true;
  };

  // Advance to next step after validating current screen
  const handleNext = () => {
    let isValid = true;
    if (currentStep === 1) isValid = validateScreen1();
    else if (currentStep === 2) isValid = validateScreen2();
    else if (currentStep === 3) isValid = validateScreen3();
    else if (currentStep === 4) isValid = validateScreen4();

    if (isValid) {
      setErrorMessage(null);
      setCurrentStep((prev) => Math.min(prev + 1, 5));
    }
  };

  // Move back to previous step
  const handleBack = () => {
    setErrorMessage(null);
    setCurrentStep((prev) => Math.max(prev - 1, 1));
  };

  // Screen 5: Save field to FastAPI backend and show success screen
  const handleSaveField = async () => {
    setIsSaving(true);
    setSaveError(null);

    try {
      // 1. Coordinates: use real selected coordinates (or fallback parse if needed)
      const latitude =
        formData.latitude !== null && formData.latitude !== undefined
          ? formData.latitude
          : parseCoordinates(formData.location).latitude;
      const longitude =
        formData.longitude !== null && formData.longitude !== undefined
          ? formData.longitude
          : parseCoordinates(formData.location).longitude;

      // 2. Map water source to allowed backend enum ("Borewell" | "Canal" | "Tank" | "Rain-fed")
      const waterSource = mapWaterSource(formData.waterSource);

      // 3. Optional pump flow rate and horsepower
      const pumpFlowRate =
        formData.pumpFlowRateUnknown || !formData.pumpFlowRate || Number(formData.pumpFlowRate) <= 0
          ? null
          : Number(formData.pumpFlowRate);

      const pumpHp =
        formData.pumpHpUnknown || !formData.pumpHp || Number(formData.pumpHp) <= 0
          ? null
          : Number(formData.pumpHp);

      // 4. Sowing date (null if not sown yet)
      const sowingDate = formData.notSownYet || !formData.sowingDate
        ? null
        : formData.sowingDate;

      // 5. Sensor and device ID (null if no sensor)
      const hasSensor = Boolean(formData.hasSensor);
      const deviceId = hasSensor && formData.deviceId.trim() ? formData.deviceId.trim() : null;

      // 6. Farmer: inferred by backend from token
      const payload: FieldCreateData = {
        nickname: formData.nickname.trim() || null,
        latitude,
        longitude,
        area: Number(formData.areaSize),
        area_unit: formData.areaUnit,
        crop: formData.cropName.trim(),
        sowing_date: sowingDate,
        soil_type: formData.soilType,
        water_source: waterSource,
        irrigation_method: formData.irrigationMethod,
        pump_flow_rate: pumpFlowRate,
        pump_hp: pumpHp,
        has_sensor: hasSensor,
        device_id: deviceId,
      };

      const created = await createField(payload);
      if (created) {
        setFormData((prev) => ({
          ...prev,
          id: String(created.id),
          farmerId: created.farmer_id || prev.farmerId,
        }));
        if (created.device_key) {
          setPendingSensorKey(created.device_key);
        } else {
          setIsSaved(true);
        }
      }
    } catch (err: any) {
      // Backend validation errors (e.g. duplicate device ID) are presented as a short plain sentence
      setSaveError(err?.message || t("errors.saveGeneric"));
    } finally {
      setIsSaving(false);
    }
  };

  // Reset form to register another field
  const handleRegisterAnother = () => {
    const farmer = getFarmer();
    setFormData({
      ...initialFieldFormData,
      farmerId: farmer?.farmer_id || "",
    });
    setCurrentStep(1);
    setPendingSensorKey(null);
    setIsSaved(false);
    setErrorMessage(null);
    setSaveError(null);
  };

  // -------------------------------------------------------------
  // SENSOR KEY PANEL (Shown once before leaving or going to dashboard)
  // -------------------------------------------------------------
  if (pendingSensorKey) {
    return (
      <SensorKeyPanel
        deviceKey={pendingSensorKey}
        onClose={() => {
          setPendingSensorKey(null);
          setIsSaved(true);
        }}
      />
    );
  }

  // -------------------------------------------------------------
  // SUCCESS SCREEN (After saving field)
  // -------------------------------------------------------------
  if (isSaved) {
    const stage = calculateGrowthStage(formData.sowingDate, formData.notSownYet);
    const displayName = formData.nickname.trim() || t("success.fieldFallback", { id: formData.id });

    return (
      <div className="bg-white rounded-3xl p-6 sm:p-10 border border-[#DCD6C0] shadow-sm flex flex-col items-center text-center gap-6">
        {/* Success badge */}
        <div className="w-20 h-20 rounded-3xl bg-[#EAF5EB] border-2 border-[#A3D9A5] flex items-center justify-center text-4xl shadow-sm">
          ✅
        </div>

        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-[#2E7D32] bg-[#EAF5EB] px-3.5 py-1 rounded-full border border-[#A3D9A5]">
            {t("success.badge")}
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[#1B2D21] mt-3">
            {t("success.title")}
          </h2>
          <p className="text-sm sm:text-base text-[#5F6E62] max-w-md mt-2">
            {t.rich("success.subtitle", {
              name: displayName,
              bold: (chunks) => <strong className="text-[#1B2D21]">{chunks}</strong>,
            })}
          </p>
        </div>

        {/* Saved field key specs card */}
        <div className="w-full bg-[#FAF7EE] rounded-2xl p-4 sm:p-5 border border-[#D1CAAD] text-left flex flex-col gap-2.5">
          <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
            <span className="text-xs font-bold uppercase text-[#5F6E62]">{t("success.fieldId")}</span>
            <span className="text-sm font-mono font-bold text-[#1B2D21]">
              🏷️ {formData.id}
            </span>
          </div>
          <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
            <span className="text-xs font-bold uppercase text-[#5F6E62]">{t("success.cropAndStage")}</span>
            <span className="text-sm font-bold text-[#235334]">
              🌾 {translateOptionValue(formData.cropName, tRoot)} ({translateOptionValue(stage, tRoot)})
            </span>
          </div>
          <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
            <span className="text-xs font-bold uppercase text-[#5F6E62]">{t("success.totalArea")}</span>
            <span className="text-sm font-bold text-[#1B2D21]">
              📐 {formData.areaSize} {formData.areaUnit}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-[#5F6E62]">{t("success.sensorDevice")}</span>
            <span className="text-sm font-bold text-[#1B2D21]">
              {formData.hasSensor ? `📡 ${formData.deviceId}` : t("success.noSensor")}
            </span>
          </div>
        </div>

        {/* Action buttons (at least 56px tall) */}
        <div className="w-full flex flex-col sm:flex-row gap-3 pt-2">
          <Link
            href="/fields"
            className="flex-1 min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] text-[#FAF7EE] font-bold text-base shadow-sm hover:bg-[#1A3E27] active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            <span aria-hidden="true">←</span>
            <span>{t("success.backToFields")}</span>
          </Link>

          <button
            type="button"
            onClick={handleRegisterAnother}
            className="min-h-[56px] px-6 py-3 rounded-2xl border-2 border-[#DCD6C0] bg-white text-[#1B2D21] font-bold text-base hover:bg-[#FAF7EE] active:scale-95 transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            <span aria-hidden="true">＋</span>
            <span>{t("success.registerAnother")}</span>
          </button>
        </div>
      </div>
    );
  }

  // -------------------------------------------------------------
  // MULTI-STEP FORM SHELL (Screens 1 to 5)
  // -------------------------------------------------------------
  return (
    <div className="flex flex-col gap-6">
      {/* 
        ============================================================
        1. PROGRESS INDICATOR (Step X of 5)
        ============================================================
      */}
      <div className="bg-white rounded-3xl p-5 sm:p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-2xl" aria-hidden="true">
              {stepConfig[currentStep - 1].icon}
            </span>
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-[#235334]">
                {t("steps.stepOf", { current: currentStep })}
              </span>
              <h2 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
                {stepConfig[currentStep - 1].title}
              </h2>
            </div>
          </div>
          <span className="text-xs font-bold text-[#5F6E62] bg-[#EFEAD8] px-3 py-1 rounded-full border border-[#D1CAAD]">
            {t("steps.percentComplete", { percent: Math.round((currentStep / 5) * 100) })}
          </span>
        </div>

        {/* Progress bar track */}
        <div
          className="w-full h-3 bg-[#EFEAD8] rounded-full overflow-hidden border border-[#D1CAAD]"
          role="progressbar"
          aria-valuenow={currentStep}
          aria-valuemin={1}
          aria-valuemax={5}
        >
          <div
            className="h-full bg-[#235334] rounded-full transition-all duration-300"
            style={{ width: `${(currentStep / 5) * 100}%` }}
          />
        </div>

        {/* Multi-step mini badges */}
        <div className="grid grid-cols-5 gap-1.5 pt-1">
          {stepConfig.map((s) => {
            const isCompleted = s.step < currentStep;
            const isCurrent = s.step === currentStep;

            return (
              <button
                key={s.step}
                type="button"
                onClick={() => {
                  // Allow jumping to already completed steps
                  if (s.step < currentStep) {
                    setErrorMessage(null);
                    setCurrentStep(s.step);
                  }
                }}
                className={`py-1.5 px-1 rounded-xl text-center text-[11px] sm:text-xs font-bold flex flex-col items-center justify-center gap-0.5 border transition-all ${
                  isCurrent
                    ? "bg-[#235334] text-[#FAF7EE] border-[#235334]"
                    : isCompleted
                    ? "bg-[#EAF5EB] text-[#2E7D32] border-[#A3D9A5] hover:bg-[#d8eedb] cursor-pointer"
                    : "bg-[#FAF7EE] text-[#5F6E62] border-[#DCD6C0]"
                }`}
              >
                <span>{isCompleted ? "✓" : s.icon}</span>
                <span className="truncate max-w-full">{s.shortTitle}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Error banner (Icon + Word + Color) */}
      {errorMessage && (
        <div
          role="alert"
          className="p-4 rounded-2xl bg-[#FDF2F2] border-2 border-[#FCA5A5] text-[#C53030] flex items-start gap-3 shadow-sm"
        >
          <span className="text-2xl" aria-hidden="true">⚠️</span>
          <div>
            <p className="font-extrabold text-sm sm:text-base">{t("errors.checkStep")}</p>
            <p className="text-xs sm:text-sm font-medium mt-0.5">{errorMessage}</p>
          </div>
        </div>
      )}

      {/* 
        ============================================================
        SCREEN 1: FIELD BASICS (SRS Section 4.4)
        ============================================================
      */}
      {currentStep === 1 && (
        <div className="bg-white rounded-3xl p-5 sm:p-7 border border-[#DCD6C0] shadow-sm flex flex-col gap-6">
          <div className="border-b border-[#EFEAD8] pb-3">
            <h3 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
              {t("step1.title")}
            </h3>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {t("step1.subtitle")}
            </p>
          </div>

          {/* 1. Field ID */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>🏷️</span>
                <span>{t("step1.fieldIdLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#5F6E62] bg-[#EFEAD8] px-2.5 py-0.5 rounded-full border border-[#D1CAAD]">
                {t("step1.autoGenerated")}
              </span>
            </div>
            <div className="min-h-[56px] px-4 py-3 rounded-2xl bg-[#F4F1E6] border border-[#DCD6C0] text-[#1B2D21] flex items-center justify-between">
              <span className={formData.id ? "font-mono font-bold" : "text-[#5F6E62] font-medium"}>
                {formData.id || t("step1.assignedWhenSaved")}
              </span>
              <span className="text-xs font-sans font-medium text-[#5F6E62]">
                {t("step1.notEditable")}
              </span>
            </div>
          </div>

          {/* 2. Field Nickname (Optional) */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label
                htmlFor="nickname-input"
                className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2"
              >
                <span>🏷️</span>
                <span>{t("step1.nicknameLabel")}</span>
              </label>
              <span className="text-xs text-[#5F6E62] font-semibold">{t("common.optional")}</span>
            </div>
            <input
              id="nickname-input"
              type="text"
              value={formData.nickname}
              onChange={(e) => updateField("nickname", e.target.value)}
              placeholder={t("step1.nicknamePlaceholder")}
              className="min-h-[56px] px-4 py-3 rounded-2xl border border-[#DCD6C0] bg-white text-base text-[#1B2D21] placeholder-[#8F9E92] focus:outline-none focus:ring-2 focus:ring-[#235334] transition-all"
            />
          </div>

          {/* 3. Field Location (Required) */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <MapPinIcon className="w-4 h-4 text-[#235334]" />
                <span>{t("step1.locationLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>

            <LocationPicker
              value={
                formData.latitude !== null &&
                formData.latitude !== undefined &&
                formData.longitude !== null &&
                formData.longitude !== undefined
                  ? {
                      latitude: formData.latitude,
                      longitude: formData.longitude,
                      placeName: formData.location,
                    }
                  : null
              }
              onChange={(val) => {
                if (val) {
                  updateField("location", val.placeName || "");
                  updateField("latitude", val.latitude);
                  updateField("longitude", val.longitude);
                } else {
                  updateField("location", "");
                  updateField("latitude", null);
                  updateField("longitude", null);
                }
              }}
            />
          </div>

          {/* 4. Field Area (Required) */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label
                htmlFor="area-input"
                className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2"
              >
                <span>📐</span>
                <span>{t("step1.areaLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>

            <div className="flex flex-col sm:flex-row gap-3 mt-1">
              <div className="flex-1">
                <input
                  id="area-input"
                  type="number"
                  step="0.1"
                  min="0.1"
                  value={formData.areaSize}
                  onChange={(e) =>
                    updateField(
                      "areaSize",
                      e.target.value === "" ? "" : Number(e.target.value)
                    )
                  }
                  placeholder={t("step1.areaPlaceholder")}
                  className="w-full min-h-[56px] px-4 py-3 rounded-2xl border border-[#DCD6C0] bg-white text-base sm:text-lg font-bold text-[#1B2D21] placeholder-[#8F9E92] focus:outline-none focus:ring-2 focus:ring-[#235334] transition-all"
                />
              </div>

              <div className="flex gap-2">
                {areaUnitOptions.map((opt) => {
                  const isSelected = formData.areaUnit === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() =>
                        updateField("areaUnit", opt.id as "acres" | "guntas")
                      }
                      className={`min-h-[56px] px-4 py-2 rounded-2xl border-2 flex items-center gap-2 font-bold text-sm sm:text-base transition-all cursor-pointer ${
                        isSelected
                          ? "border-[#235334] bg-[#EAF5EB] text-[#235334] shadow-sm"
                          : "border-[#DCD6C0] bg-white text-[#5F6E62] hover:bg-[#FAF7EE]"
                      }`}
                    >
                      <span className="text-xl" aria-hidden="true">{opt.icon}</span>
                      <span>{opt.labelKey ? tRoot(opt.labelKey) : opt.label}</span>
                      {isSelected && (
                        <span className="text-xs text-[#2E7D32]">✓</span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 
        ============================================================
        SCREEN 2: CROP (SRS Section 4.4)
        ============================================================
      */}
      {currentStep === 2 && (
        <div className="bg-white rounded-3xl p-5 sm:p-7 border border-[#DCD6C0] shadow-sm flex flex-col gap-6">
          <div className="border-b border-[#EFEAD8] pb-3">
            <h3 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
              {t("step2.title")}
            </h3>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {t("step2.subtitle")}
            </p>
          </div>

          {/* 1. Crop Name Options Cards */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>🌾</span>
                <span>{t("step2.selectCropLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>
            <p className="text-xs text-[#5F6E62]">
              {t("step2.selectCropHint")}
            </p>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 sm:gap-3 mt-1">
              {cropOptions.map((crop) => {
                const isSelected = formData.cropName === crop.label;
                return (
                  <button
                    key={crop.id}
                    type="button"
                    onClick={() => updateField("cropName", crop.label)}
                    className={`min-h-[72px] p-3 rounded-2xl border-2 flex flex-col items-center justify-center text-center transition-all cursor-pointer ${
                      isSelected
                        ? "border-[#235334] bg-[#EAF5EB] shadow-sm scale-[1.02]"
                        : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                    }`}
                  >
                    <span className="text-2xl" aria-hidden="true">{crop.icon}</span>
                    <span className="font-extrabold text-xs sm:text-sm text-[#1B2D21] mt-1">
                      {crop.labelKey ? tRoot(crop.labelKey) : crop.label}
                    </span>
                    {isSelected && (
                      <span className="text-[10px] font-bold text-[#2E7D32] bg-white px-2 py-0.5 rounded-full border border-[#A3D9A5] mt-1">
                        {t("common.selected")}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Sowing Date Picker & "Not Sown Yet" Toggle */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <label
                htmlFor="sowing-date"
                className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2"
              >
                <span>📅</span>
                <span>{t("step2.sowingDateLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>
            <p className="text-xs text-[#5F6E62]">
              {t("step2.sowingDateHint")}
            </p>

            <div className="flex flex-col sm:flex-row gap-3">
              {/* Date Input */}
              <div className="flex-1">
                <input
                  id="sowing-date"
                  type="date"
                  disabled={formData.notSownYet}
                  value={formData.sowingDate}
                  onChange={(e) => {
                    updateField("sowingDate", e.target.value);
                    if (formData.notSownYet) {
                      updateField("notSownYet", false);
                    }
                  }}
                  className={`w-full min-h-[56px] px-4 py-3 rounded-2xl border text-base font-bold transition-all ${
                    formData.notSownYet
                      ? "bg-[#F4F1E6] border-[#DCD6C0] text-[#8F9E92] cursor-not-allowed"
                      : "bg-white border-[#DCD6C0] text-[#1B2D21] focus:ring-2 focus:ring-[#235334]"
                  }`}
                />
              </div>

              {/* "Not sown yet" option button */}
              <button
                type="button"
                onClick={() => {
                  const nextState = !formData.notSownYet;
                  updateField("notSownYet", nextState);
                  if (nextState) {
                    updateField("sowingDate", "");
                  }
                }}
                className={`min-h-[56px] px-5 py-3 rounded-2xl border-2 flex items-center justify-center gap-2 font-bold text-sm sm:text-base transition-all cursor-pointer ${
                  formData.notSownYet
                    ? "border-[#235334] bg-[#EAF5EB] text-[#235334] shadow-sm"
                    : "border-[#DCD6C0] bg-white text-[#5F6E62] hover:bg-[#FAF7EE]"
                }`}
              >
                <span className="text-xl" aria-hidden="true">🌱</span>
                <span>{t("step2.notSownYet")}</span>
                {formData.notSownYet && (
                  <span className="text-xs text-[#2E7D32]">✓</span>
                )}
              </button>
            </div>

            {/* Calculated stage hint */}
            {(formData.sowingDate || formData.notSownYet) && (
              <div className="p-3 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] flex items-center gap-2 text-xs sm:text-sm text-[#235334]">
                <span>📈</span>
                <span>
                  <strong>{t("step2.calculatedStageLabel")}</strong>{" "}
                  {translateOptionValue(calculateGrowthStage(formData.sowingDate, formData.notSownYet), tRoot)}
                </span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* 
        ============================================================
        SCREEN 3: SOIL AND WATER (SRS Section 4.4)
        ============================================================
      */}
      {currentStep === 3 && (
        <div className="bg-white rounded-3xl p-5 sm:p-7 border border-[#DCD6C0] shadow-sm flex flex-col gap-6">
          <div className="border-b border-[#EFEAD8] pb-3">
            <h3 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
              {t("step3.title")}
            </h3>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {t("step3.subtitle")}
            </p>
          </div>

          {/* 1. Soil Type Cards */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>🏖️</span>
                <span>{t("step3.soilTypeLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-1">
              {soilTypeOptions.map((soil) => {
                const isSelected = formData.soilType === soil.label;
                return (
                  <button
                    key={soil.id}
                    type="button"
                    onClick={() => updateField("soilType", soil.label)}
                    className={`min-h-[76px] p-3.5 rounded-2xl border-2 flex flex-col items-start justify-center text-left transition-all cursor-pointer ${
                      isSelected
                        ? "border-[#235334] bg-[#EAF5EB] shadow-sm"
                        : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                    }`}
                  >
                    <div className="flex items-center justify-between w-full">
                      <div className="flex items-center gap-2">
                        <span className="text-xl" aria-hidden="true">{soil.icon}</span>
                        <span className="font-extrabold text-sm sm:text-base text-[#1B2D21]">
                          {soil.labelKey ? tRoot(soil.labelKey) : soil.label}
                        </span>
                      </div>
                      {isSelected && (
                        <span className="text-xs font-bold text-[#2E7D32] bg-white px-1.5 py-0.2 rounded-full border border-[#A3D9A5]">
                          ✓
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-[#5F6E62] mt-1 leading-snug">
                      {soil.hintKey ? tRoot(soil.hintKey) : soil.hint}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Water Source Cards */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>🚰</span>
                <span>{t("step3.waterSourceLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-1">
              {waterSourceOptions.map((src) => {
                const isSelected = formData.waterSource === src.label;
                return (
                  <button
                    key={src.id}
                    type="button"
                    onClick={() => updateField("waterSource", src.label)}
                    className={`min-h-[76px] p-3.5 rounded-2xl border-2 flex flex-col items-start justify-center text-left transition-all cursor-pointer ${
                      isSelected
                        ? "border-[#235334] bg-[#EAF5EB] shadow-sm"
                        : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                    }`}
                  >
                    <div className="flex items-center justify-between w-full">
                      <div className="flex items-center gap-2">
                        <span className="text-xl" aria-hidden="true">{src.icon}</span>
                        <span className="font-extrabold text-sm sm:text-base text-[#1B2D21]">
                          {src.labelKey ? tRoot(src.labelKey) : src.label}
                        </span>
                      </div>
                      {isSelected && (
                        <span className="text-xs font-bold text-[#2E7D32] bg-white px-1.5 py-0.2 rounded-full border border-[#A3D9A5]">
                          ✓
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-[#5F6E62] mt-1 leading-snug">
                      {src.hintKey ? tRoot(src.hintKey) : src.hint}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 3. Irrigation Method Cards */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>🚿</span>
                <span>{t("step3.irrigationMethodLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-1">
              {irrigationMethodOptions.map((method) => {
                const isSelected = formData.irrigationMethod === method.label;
                return (
                  <button
                    key={method.id}
                    type="button"
                    onClick={() => updateField("irrigationMethod", method.label)}
                    className={`min-h-[76px] p-3.5 rounded-2xl border-2 flex flex-col items-start justify-center text-left transition-all cursor-pointer ${
                      isSelected
                        ? "border-[#235334] bg-[#EAF5EB] shadow-sm"
                        : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                    }`}
                  >
                    <div className="flex items-center justify-between w-full">
                      <div className="flex items-center gap-2">
                        <span className="text-xl" aria-hidden="true">{method.icon}</span>
                        <span className="font-extrabold text-sm sm:text-base text-[#1B2D21]">
                          {method.labelKey ? tRoot(method.labelKey) : method.label}
                        </span>
                      </div>
                      {isSelected && (
                        <span className="text-xs font-bold text-[#2E7D32] bg-white px-1.5 py-0.2 rounded-full border border-[#A3D9A5]">
                          ✓
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-[#5F6E62] mt-1 leading-snug">
                      {method.hintKey ? tRoot(method.hintKey) : method.hint}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 4. Pump Flow Rate and Horsepower */}
          <div className="flex flex-col gap-4 pt-2 border-t border-[#EFEAD8]">
            {/* Flow Rate Input */}
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <label
                  htmlFor="flowrate-input"
                  className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2"
                >
                  <ZapIcon className="w-4 h-4 text-[#235334]" />
                  <span>{t("step3.pumpFlowLabel")}</span>
                </label>
                <span className="text-xs text-[#5F6E62] font-semibold">{t("common.optional")}</span>
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                <div
                  className={`relative flex-1 flex items-center min-h-[56px] rounded-2xl border transition-all ${
                    formData.pumpFlowRateUnknown
                      ? "bg-[#F4F1E6] border-[#DCD6C0] cursor-not-allowed"
                      : "bg-white border-[#DCD6C0] focus-within:ring-2 focus-within:ring-[#235334]"
                  }`}
                >
                  <input
                    id="flowrate-input"
                    type="number"
                    min={1}
                    disabled={formData.pumpFlowRateUnknown}
                    value={formData.pumpFlowRate}
                    onChange={(e) => {
                      updateField(
                        "pumpFlowRate",
                        e.target.value === "" ? "" : Number(e.target.value)
                      );
                    }}
                    placeholder={t("step3.pumpFlowPlaceholder")}
                    className={`w-full h-full pl-4 pr-16 py-3 rounded-2xl bg-transparent text-base font-bold outline-none ${
                      formData.pumpFlowRateUnknown
                        ? "text-[#8F9E92] cursor-not-allowed"
                        : "text-[#1B2D21]"
                    }`}
                  />
                  <span
                    className="absolute right-4 text-xs sm:text-sm font-bold text-[#5F6E62] pointer-events-none select-none"
                    aria-hidden="true"
                  >
                    L/h
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    const nextUnknown = !formData.pumpFlowRateUnknown;
                    updateField("pumpFlowRateUnknown", nextUnknown);
                    if (nextUnknown) {
                      updateField("pumpFlowRate", "");
                    }
                  }}
                  className={`min-h-[56px] px-5 py-3 rounded-2xl border-2 flex items-center justify-center gap-2 font-bold text-sm sm:text-base transition-all cursor-pointer ${
                    formData.pumpFlowRateUnknown
                      ? "border-[#235334] bg-[#EAF5EB] text-[#235334] shadow-sm"
                      : "border-[#DCD6C0] bg-white text-[#5F6E62] hover:bg-[#FAF7EE]"
                  }`}
                >
                  <HelpCircleIcon className="w-5 h-5 text-[#5F6E62]" />
                  <span>{t("step3.dontKnow")}</span>
                  {formData.pumpFlowRateUnknown && (
                    <span className="text-xs font-bold text-[#2E7D32] bg-white p-1 rounded-full border border-[#A3D9A5]">
                      <CheckIcon className="w-3.5 h-3.5" />
                    </span>
                  )}
                </button>
              </div>
            </div>

            {/* Pump Horsepower Option Cards */}
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                  <ZapIcon className="w-4 h-4 text-[#235334]" />
                  <span>{t("step3.pumpHpLabel")}</span>
                </label>
                <span className="text-xs text-[#5F6E62] font-semibold">{t("common.optional")}</span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {pumpHpOptions.map((opt) => {
                  const isSelected = formData.pumpHp === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      aria-pressed={isSelected}
                      onClick={() => {
                        if (isSelected) {
                          updateField("pumpHp", "");
                        } else {
                          updateField("pumpHp", opt.value);
                          updateField("pumpHpUnknown", false);
                        }
                      }}
                      className={`min-h-[56px] p-3 rounded-2xl border-2 flex items-center justify-between text-left transition-all cursor-pointer ${
                        isSelected
                          ? "border-[#235334] bg-[#EAF5EB] text-[#235334] shadow-sm font-extrabold"
                          : "border-[#DCD6C0] bg-white text-[#1B2D21] hover:bg-[#FAF7EE] font-bold"
                      }`}
                    >
                      <span className="text-sm sm:text-base">{opt.label}</span>
                      {isSelected && (
                        <span className="text-xs font-bold text-[#2E7D32] bg-white p-1 rounded-full border border-[#A3D9A5]">
                          <CheckIcon className="w-3.5 h-3.5" />
                        </span>
                      )}
                    </button>
                  );
                })}

                {/* "I don't know" card for horsepower */}
                <button
                  type="button"
                  aria-pressed={Boolean(formData.pumpHpUnknown)}
                  onClick={() => {
                    const nextUnknown = !formData.pumpHpUnknown;
                    updateField("pumpHpUnknown", nextUnknown);
                    if (nextUnknown) {
                      updateField("pumpHp", "");
                    }
                  }}
                  className={`min-h-[56px] p-3 rounded-2xl border-2 flex items-center justify-between text-left transition-all cursor-pointer ${
                    formData.pumpHpUnknown
                      ? "border-[#235334] bg-[#EAF5EB] text-[#235334] shadow-sm font-extrabold"
                      : "border-[#DCD6C0] bg-white text-[#5F6E62] hover:bg-[#FAF7EE] font-bold"
                  }`}
                >
                  <span className="text-sm sm:text-base">{t("step3.dontKnow")}</span>
                  {formData.pumpHpUnknown && (
                    <span className="text-xs font-bold text-[#2E7D32] bg-white p-1 rounded-full border border-[#A3D9A5]">
                      <CheckIcon className="w-3.5 h-3.5" />
                    </span>
                  )}
                </button>
              </div>

              <p className="text-xs text-[#5F6E62] mt-1 leading-snug">
                {t("step3.pumpHpHint")}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* 
        ============================================================
        SCREEN 4: SENSOR DEVICE (SRS Section 4.4)
        ============================================================
      */}
      {currentStep === 4 && (
        <div className="bg-white rounded-3xl p-5 sm:p-7 border border-[#DCD6C0] shadow-sm flex flex-col gap-6">
          <div className="border-b border-[#EFEAD8] pb-3">
            <h3 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
              {t("step4.title")}
            </h3>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {t("step4.subtitle")}
            </p>
          </div>

          {/* 1. Has sensor toggle cards */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2">
                <span>📡</span>
                <span>{t("step4.sensorInstalledLabel")}</span>
              </label>
              <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                {t("common.required")}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-1">
              {/* Option A: Yes */}
              <button
                type="button"
                onClick={() => updateField("hasSensor", true)}
                className={`min-h-[72px] p-4 rounded-2xl border-2 flex flex-col items-start justify-center text-left transition-all cursor-pointer ${
                  formData.hasSensor === true
                    ? "border-[#235334] bg-[#EAF5EB] shadow-sm"
                    : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                }`}
              >
                <div className="flex items-center justify-between w-full">
                  <div className="flex items-center gap-2">
                    <span className="text-2xl" aria-hidden="true">📡</span>
                    <span className="font-extrabold text-sm sm:text-base text-[#1B2D21]">
                      {t("step4.yesInstalled")}
                    </span>
                  </div>
                  {formData.hasSensor === true && (
                    <span className="text-xs font-bold text-[#2E7D32] bg-white px-2 py-0.5 rounded-full border border-[#A3D9A5]">
                      {t("common.selected")}
                    </span>
                  )}
                </div>
                <span className="text-xs text-[#5F6E62] mt-1">
                  {t("step4.yesInstalledHint")}
                </span>
              </button>

              {/* Option B: Not yet */}
              <button
                type="button"
                onClick={() => {
                  updateField("hasSensor", false);
                  updateField("deviceId", "");
                }}
                className={`min-h-[72px] p-4 rounded-2xl border-2 flex flex-col items-start justify-center text-left transition-all cursor-pointer ${
                  formData.hasSensor === false
                    ? "border-[#235334] bg-[#EAF5EB] shadow-sm"
                    : "border-[#DCD6C0] bg-white hover:bg-[#FAF7EE]"
                }`}
              >
                <div className="flex items-center justify-between w-full">
                  <div className="flex items-center gap-2">
                    <span className="text-2xl" aria-hidden="true">⏳</span>
                    <span className="font-extrabold text-sm sm:text-base text-[#1B2D21]">
                      {t("step4.notYet")}
                    </span>
                  </div>
                  {formData.hasSensor === false && (
                    <span className="text-xs font-bold text-[#2E7D32] bg-white px-2 py-0.5 rounded-full border border-[#A3D9A5]">
                      {t("common.selected")}
                    </span>
                  )}
                </div>
                <span className="text-xs text-[#5F6E62] mt-1">
                  {t("step4.notYetHint")}
                </span>
              </button>
            </div>
          </div>

          {/* Conditional: If YES -> Show Device ID & Visual QR scan */}
          {formData.hasSensor === true && (
            <div className="flex flex-col gap-3 p-4 sm:p-5 rounded-2xl bg-[#FAF7EE] border border-[#D1CAAD]">
              <div className="flex items-center justify-between">
                <label
                  htmlFor="device-id-input"
                  className="text-sm font-extrabold text-[#1B2D21] flex items-center gap-2"
                >
                  <span>🆔</span>
                  <span>{t("step4.deviceIdLabel")}</span>
                </label>
                <span className="text-xs font-bold text-[#C53030] bg-[#FDF2F2] px-2 py-0.5 rounded-full border border-[#FCA5A5]">
                  {t("common.required")}
                </span>
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                <input
                  id="device-id-input"
                  type="text"
                  value={formData.deviceId}
                  onChange={(e) => updateField("deviceId", e.target.value)}
                  placeholder={t("step4.deviceIdPlaceholder")}
                  className="flex-1 min-h-[56px] px-4 py-3 rounded-2xl border border-[#DCD6C0] bg-white text-base font-bold text-[#1B2D21] placeholder-[#8F9E92] focus:ring-2 focus:ring-[#235334]"
                />

                {/* Visual-only QR Scanner Button */}
                <button
                  type="button"
                  onClick={() => updateField("deviceId", "SN-QR-9182")}
                  className="min-h-[56px] px-5 py-3 rounded-2xl border-2 border-[#235334] bg-white text-[#235334] hover:bg-[#EAF5EB] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer"
                >
                  <span className="text-xl" aria-hidden="true">📷</span>
                  <span>{t("step4.scanQr")}</span>
                </button>
              </div>
              <p className="text-xs text-[#5F6E62]">
                {t("step4.deviceIdHint")}
              </p>
            </div>
          )}

          {/* Conditional: If NOT YET -> Show friendly note */}
          {formData.hasSensor === false && (
            <div className="p-4 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] flex items-start gap-3">
              <span className="text-2xl" aria-hidden="true">💡</span>
              <div className="text-xs sm:text-sm text-[#235334]">
                <strong className="block font-bold">{t("step4.addLaterTitle")}</strong>
                <p className="mt-0.5 text-[#5F6E62]">
                  {t("step4.addLaterBody")}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 
        ============================================================
        SCREEN 5: REVIEW AND SAVE (SRS Section 4.4)
        ============================================================
      */}
      {currentStep === 5 && (
        <div className="bg-white rounded-3xl p-5 sm:p-7 border border-[#DCD6C0] shadow-sm flex flex-col gap-6">
          <div className="border-b border-[#EFEAD8] pb-3">
            <h3 className="text-lg sm:text-xl font-extrabold text-[#1B2D21]">
              {t("review.title")}
            </h3>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {t("review.subtitle")}
            </p>
          </div>

          {/* Plain error banner with AlertIcon if saving failed */}
          {saveError && (
            <div
              role="alert"
              className="p-4 rounded-2xl bg-[#FEE2E2] border border-[#FCA5A5] text-[#991B1B] text-sm flex items-center gap-3"
            >
              <AlertIcon className="w-5 h-5 shrink-0 text-[#DC2626]" />
              <p className="font-semibold">{saveError}</p>
            </div>
          )}

          {/* Automatic metadata card */}
          <div className="p-4 rounded-2xl bg-[#EFEAD8] border border-[#D1CAAD] flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm">
            <span className="font-bold text-[#1B2D21] flex items-center gap-1.5">
              <span>👤</span> {t("review.farmerIdLabel")} <span className="font-mono">{formData.farmerId || t("review.yourAccount")}</span>
            </span>
            <span className="font-bold text-[#5F6E62] flex items-center gap-1.5">
              <span>📅</span> {t("review.dateLabel")} {formatDate(new Date(), locale, "medium")}
            </span>
            <span className="font-bold text-[#235334] flex items-center gap-1.5">
              <span>📈</span> {t("review.stageLabel")} {translateOptionValue(calculateGrowthStage(formData.sowingDate, formData.notSownYet), tRoot)}
            </span>
          </div>

          {/* 1. Group: Field Basics */}
          <div className="p-4 sm:p-5 rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] flex flex-col gap-3">
            <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
              <div className="flex items-center gap-2">
                <span className="text-xl">📍</span>
                <h4 className="font-extrabold text-base text-[#1B2D21]">
                  {t("review.group1Title")}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setCurrentStep(1)}
                className="text-xs font-bold text-[#235334] bg-white px-3 py-1.5 rounded-xl border border-[#A3D9A5] hover:bg-[#EAF5EB] flex items-center gap-1 cursor-pointer transition-all"
              >
                <span>✏️</span>
                <span>{t("common.edit")}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs sm:text-sm">
              <div>
                <span className="text-[#5F6E62]">{t("review.fieldIdLabel")}</span>{" "}
                <strong className={formData.id ? "text-[#1B2D21] font-mono" : "text-[#5F6E62] font-semibold"}>
                  {formData.id || t("step1.assignedWhenSaved")}
                </strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.nicknameLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">
                  {formData.nickname.trim() || t("review.none")}
                </strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.locationLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">{formData.location || t("review.notChosen")}</strong>
                {formData.latitude !== null && formData.latitude !== undefined && formData.longitude !== null && formData.longitude !== undefined && (
                  <span className="block text-xs font-mono text-[#5F6E62] mt-0.5">
                    {formData.latitude.toFixed(4)}°, {formData.longitude.toFixed(4)}°
                  </span>
                )}
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.areaSizeLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">
                  {formData.areaSize} {formData.areaUnit}
                </strong>
              </div>
            </div>
          </div>

          {/* 2. Group: Crop */}
          <div className="p-4 sm:p-5 rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] flex flex-col gap-3">
            <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
              <div className="flex items-center gap-2">
                <span className="text-xl">🌾</span>
                <h4 className="font-extrabold text-base text-[#1B2D21]">
                  {t("review.group2Title")}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setCurrentStep(2)}
                className="text-xs font-bold text-[#235334] bg-white px-3 py-1.5 rounded-xl border border-[#A3D9A5] hover:bg-[#EAF5EB] flex items-center gap-1 cursor-pointer transition-all"
              >
                <span>✏️</span>
                <span>{t("common.edit")}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs sm:text-sm">
              <div>
                <span className="text-[#5F6E62]">{t("review.cropNameLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">{translateOptionValue(formData.cropName, tRoot)}</strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.sowingDateLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">
                  {formData.notSownYet ? t("step2.notSownYet") : formData.sowingDate}
                </strong>
              </div>
              <div className="sm:col-span-2">
                <span className="text-[#5F6E62]">{t("review.calculatedStageLabel")}</span>{" "}
                <strong className="text-[#235334]">
                  {translateOptionValue(calculateGrowthStage(formData.sowingDate, formData.notSownYet), tRoot)}
                </strong>
              </div>
            </div>
          </div>

          {/* 3. Group: Soil & Water */}
          <div className="p-4 sm:p-5 rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] flex flex-col gap-3">
            <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
              <div className="flex items-center gap-2">
                <span className="text-xl">🌱</span>
                <h4 className="font-extrabold text-base text-[#1B2D21]">
                  {t("review.group3Title")}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setCurrentStep(3)}
                className="text-xs font-bold text-[#235334] bg-white px-3 py-1.5 rounded-xl border border-[#A3D9A5] hover:bg-[#EAF5EB] flex items-center gap-1 cursor-pointer transition-all"
              >
                <span>✏️</span>
                <span>{t("common.edit")}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs sm:text-sm">
              <div>
                <span className="text-[#5F6E62]">{t("review.soilTypeLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">{translateOptionValue(formData.soilType, tRoot)}</strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.waterSourceLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">{translateOptionValue(formData.waterSource, tRoot)}</strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.irrigationMethodLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">{translateOptionValue(formData.irrigationMethod, tRoot)}</strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.pumpLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">
                  {(() => {
                    const hasFlow =
                      !formData.pumpFlowRateUnknown &&
                      formData.pumpFlowRate !== "" &&
                      Number(formData.pumpFlowRate) > 0;
                    const hasHp =
                      !formData.pumpHpUnknown &&
                      formData.pumpHp !== "" &&
                      formData.pumpHp !== undefined &&
                      formData.pumpHp !== null &&
                      Number(formData.pumpHp) > 0;

                    if (hasFlow) {
                      return t("review.pumpFlowValue", { flow: formatNumber(Number(formData.pumpFlowRate), locale) });
                    }
                    if (hasHp) {
                      return t("review.pumpHpValue", { hp: String(formData.pumpHp) });
                    }
                    return t("review.pumpDefault");
                  })()}
                </strong>
              </div>
            </div>
          </div>

          {/* 4. Group: Sensor Device */}
          <div className="p-4 sm:p-5 rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] flex flex-col gap-3">
            <div className="flex items-center justify-between border-b border-[#EFEAD8] pb-2">
              <div className="flex items-center gap-2">
                <span className="text-xl">📡</span>
                <h4 className="font-extrabold text-base text-[#1B2D21]">
                  {t("review.group4Title")}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setCurrentStep(4)}
                className="text-xs font-bold text-[#235334] bg-white px-3 py-1.5 rounded-xl border border-[#A3D9A5] hover:bg-[#EAF5EB] flex items-center gap-1 cursor-pointer transition-all"
              >
                <span>✏️</span>
                <span>{t("common.edit")}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs sm:text-sm">
              <div>
                <span className="text-[#5F6E62]">{t("review.deviceStatusLabel")}</span>{" "}
                <strong className="text-[#1B2D21]">
                  {formData.hasSensor ? t("review.installed") : t("review.notYetAddLater")}
                </strong>
              </div>
              <div>
                <span className="text-[#5F6E62]">{t("review.deviceIdLabel")}</span>{" "}
                <strong className="text-[#1B2D21] font-mono">
                  {formData.hasSensor ? formData.deviceId : t("review.none")}
                </strong>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 
        ============================================================
        NAVIGATION BUTTONS (Next / Back / Save)
        - Big tap-friendly buttons (at least 56px tall)
        - Pairs text with icons
        ============================================================
      */}
      <div className="flex items-center justify-between gap-3 pt-2">
        {/* Back / Cancel button */}
        {currentStep === 1 ? (
          <Link
            href="/fields"
            className="min-h-[56px] min-w-[120px] px-5 py-3 rounded-2xl border-2 border-[#DCD6C0] bg-white text-[#5F6E62] hover:bg-[#FAF7EE] font-bold text-base flex items-center justify-center gap-2 active:scale-95 transition-all cursor-pointer"
          >
            <span aria-hidden="true">✕</span>
            <span>{t("common.cancel")}</span>
          </Link>
        ) : (
          <button
            type="button"
            onClick={handleBack}
            className="min-h-[56px] min-w-[120px] px-5 py-3 rounded-2xl border-2 border-[#DCD6C0] bg-white text-[#1B2D21] hover:bg-[#FAF7EE] font-bold text-base flex items-center justify-center gap-2 active:scale-95 transition-all cursor-pointer"
          >
            <span aria-hidden="true">←</span>
            <span>{t("common.back")}</span>
          </button>
        )}

        {/* Next step or Save Field button */}
        {currentStep < 5 ? (
          <button
            type="button"
            onClick={handleNext}
            className="flex-1 min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] text-[#FAF7EE] hover:bg-[#1A3E27] font-bold text-base sm:text-lg flex items-center justify-center gap-2 shadow-sm active:scale-95 transition-all cursor-pointer"
          >
            <span>{t("steps.next", { title: stepConfig[currentStep].title })}</span>
            <span aria-hidden="true">→</span>
          </button>
        ) : (
          <button
            type="button"
            disabled={isSaving}
            onClick={handleSaveField}
            className={`flex-1 min-h-[56px] px-6 py-3 rounded-2xl font-bold text-base sm:text-lg flex items-center justify-center gap-2 shadow-sm transition-all ${
              isSaving
                ? "bg-[#5F6E62] text-[#FAF7EE] opacity-75 cursor-not-allowed"
                : "bg-[#235334] text-[#FAF7EE] hover:bg-[#1A3E27] active:scale-95 cursor-pointer"
            }`}
          >
            <span>{isSaving ? t("common.saving") : t("common.saveField")}</span>
            {!isSaving && <span aria-hidden="true">✓</span>}
          </button>
        )}
      </div>
    </div>
  );
}
