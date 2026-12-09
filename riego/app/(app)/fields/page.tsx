"use client";

// Fields Page
// Displays all registered fields from the FastAPI backend and provides an "Add Field" action
// Handles loading states (LoadingCard), error recovery (ErrorNotice), and empty state

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  getFields,
  getFieldConditions,
  getSensorHistory,
  updateFieldLocation,
  reversePlace,
} from "@/lib/api";
import { BackendField, FieldConditions } from "@/lib/types";
import { calculateDailyAverages } from "@/lib/fieldStatus";
import { useLocale, useTranslations } from "next-intl";
import FieldCard from "@/components/FieldCard";
import LoadingCard from "@/components/LoadingCard";
import ErrorNotice from "@/components/ErrorNotice";
import ManualReadingModal from "@/components/ManualReadingModal";
import LocationPicker, { LocationValue } from "@/components/LocationPicker";
import { CloseIcon, AlertIcon, ClockIcon } from "@/components/icons";
import { loadDashboardCache, saveDashboardCache } from "@/lib/cache";
import { formatLastUpdatedIST } from "@/lib/dateUtils";

// In-memory cache for reverse-geocoded place names so we do not repeatedly call the API
const placeNameCache: Record<number, string> = {};

interface FieldItem {
  field: BackendField;
  conditions?: FieldConditions | null;
  conditionsError?: boolean;
  trendData?: number[];
}

export default function FieldsPage() {
  const locale = useLocale();
  const t = useTranslations();
  const tFields = useTranslations("fields");
  const [items, setItems] = useState<FieldItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [usingCache, setUsingCache] = useState<boolean>(false);
  const [lastUpdatedTime, setLastUpdatedTime] = useState<string | null>(null);
  const [selectedFieldForReading, setSelectedFieldForReading] = useState<BackendField | null>(null);

  // Place names for fields: field.id -> string
  const [placeNames, setPlaceNames] = useState<Record<number, string>>({});

  // Location modal state
  const [selectedFieldForLocation, setSelectedFieldForLocation] = useState<BackendField | null>(null);
  const [newLocation, setNewLocation] = useState<LocationValue | null>(null);
  const [savingLocation, setSavingLocation] = useState<boolean>(false);
  const [locationModalError, setLocationModalError] = useState<string | null>(null);

  const loadFieldsData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setUsingCache(false);
    setLastUpdatedTime(null);
    try {
      // 1. Fetch real fields from backend
      const fields = await getFields();

      // Fetch place names for fields with non-placeholder coordinates (quietly in the background)
      fields.forEach(async (f) => {
        const isPlaceholder =
          Math.abs(f.latitude - 13.0827) < 0.0001 &&
          Math.abs(f.longitude - 77.5877) < 0.0001;
        if (isPlaceholder) return;

        if (placeNameCache[f.id]) {
          setPlaceNames((prev) => ({ ...prev, [f.id]: placeNameCache[f.id] }));
          return;
        }

        try {
          const res = await reversePlace(f.latitude, f.longitude);
          if (res && res.name) {
            const label = res.state
              ? tFields("nearPlaceWithState", { name: res.name, state: res.state })
              : tFields("nearPlace", { name: res.name });
            placeNameCache[f.id] = label;
            setPlaceNames((prev) => ({ ...prev, [f.id]: label }));
          }
        } catch {
          // Skip quietly on failure
        }
      });

      // 2. Fetch conditions and 7-day sensor history for each field in parallel
      const [conditionsResults, historyResults] = await Promise.all([
        Promise.allSettled(fields.map((f) => getFieldConditions(f.id))),
        Promise.allSettled(fields.map((f) => getSensorHistory(f.id, 168))),
      ]);

      const fieldItems: FieldItem[] = fields.map((field, idx) => {
        const cRes = conditionsResults[idx];
        const hRes = historyResults[idx];

        let trendData: number[] | undefined = undefined;
        if (hRes.status === "fulfilled") {
          const daily = calculateDailyAverages(hRes.value.readings, locale);
          if (daily.length >= 2) {
            trendData = daily.map((d) => d.moisture);
          }
        }

        if (cRes.status === "fulfilled") {
          return {
            field,
            conditions: cRes.value,
            conditionsError: false,
            trendData,
          };
        } else {
          return {
            field,
            conditions: null,
            conditionsError: true,
            trendData,
          };
        }
      });

      setItems(fieldItems);

      // Build conditions map and save to cache for offline fallback
      const condMap: Record<number, FieldConditions> = {};
      fields.forEach((field, idx) => {
        const cRes = conditionsResults[idx];
        if (cRes.status === "fulfilled") {
          condMap[field.id] = cRes.value;
        }
      });

      saveDashboardCache({
        savedAt: new Date().toISOString(),
        fields,
        conditionsByFieldId: condMap,
      });
    } catch (err: any) {
      // Offline fallback: try cache
      const cached = loadDashboardCache();
      if (cached && cached.fields) {
        setUsingCache(true);
        setLastUpdatedTime(formatLastUpdatedIST(cached.savedAt, locale));
        const fieldItems: FieldItem[] = cached.fields.map((field) => ({
          field,
          conditions: cached.conditionsByFieldId?.[field.id] || null,
          conditionsError: !cached.conditionsByFieldId?.[field.id],
          trendData: undefined,
        }));
        setItems(fieldItems);
      } else {
        setError(err?.message || tFields("loadError"));
      }
    } finally {
      setLoading(false);
    }
  }, [tFields, locale]);

  useEffect(() => {
    loadFieldsData();
  }, [loadFieldsData]);

  // Refresh a single field's conditions and history after a manual reading is saved
  const handleFieldReadingSaved = async (fieldId: number) => {
    try {
      const [cRes, hRes] = await Promise.allSettled([
        getFieldConditions(fieldId),
        getSensorHistory(fieldId, 168),
      ]);

      setItems((prev) =>
        prev.map((item) => {
          if (item.field.id !== fieldId) return item;

          let trendData: number[] | undefined = undefined;
          if (hRes.status === "fulfilled") {
            const daily = calculateDailyAverages(hRes.value.readings, locale);
            if (daily.length >= 2) {
              trendData = daily.map((d) => d.moisture);
            }
          }

          if (cRes.status === "fulfilled") {
            return {
              ...item,
              conditions: cRes.value,
              conditionsError: false,
              trendData,
            };
          }
          return item;
        })
      );
    } catch {
      // Ignore background refresh errors
    }
  };

  const handleOpenLocationModal = (field: BackendField) => {
    setSelectedFieldForLocation(field);
    setLocationModalError(null);

    const isPlaceholder =
      Math.abs(field.latitude - 13.0827) < 0.0001 &&
      Math.abs(field.longitude - 77.5877) < 0.0001;

    if (isPlaceholder) {
      setNewLocation(null);
    } else {
      setNewLocation({
        latitude: field.latitude,
        longitude: field.longitude,
        placeName: placeNames[field.id] || "",
      });
    }
  };

  const handleCloseLocationModal = () => {
    if (savingLocation) return;
    setSelectedFieldForLocation(null);
    setNewLocation(null);
    setLocationModalError(null);
  };

  const handleSaveLocation = async () => {
    if (!selectedFieldForLocation) return;
    if (!newLocation || newLocation.latitude == null || newLocation.longitude == null) {
      setLocationModalError(tFields("selectLocationFirst"));
      return;
    }

    setSavingLocation(true);
    setLocationModalError(null);
    try {
      await updateFieldLocation(
        selectedFieldForLocation.id,
        newLocation.latitude,
        newLocation.longitude
      );

      // Update in-memory place name cache if placeName was resolved
      if (newLocation.placeName) {
        placeNameCache[selectedFieldForLocation.id] = newLocation.placeName;
        setPlaceNames((prev) => ({
          ...prev,
          [selectedFieldForLocation.id]: newLocation.placeName!,
        }));
      }

      // Clear dashboard cache so dashboard re-fetches fresh weather
      try {
        localStorage.removeItem("riego_dashboard_v1");
      } catch {
        // ignore
      }

      setSelectedFieldForLocation(null);
      setNewLocation(null);

      // Reload fields data to reflect new coordinates and weather
      await loadFieldsData();
    } catch (err: any) {
      setLocationModalError(
        err?.message || tFields("saveLocationError")
      );
    } finally {
      setSavingLocation(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 lg:gap-8 max-w-full overflow-x-hidden">
      {/* Offline / cache notice */}
      {usingCache && (
        <div className="flex items-center gap-3 bg-[#FEF3C7] border border-[#FCD34D] rounded-2xl px-4 py-3 text-sm text-[#92400E]">
          <ClockIcon className="w-5 h-5 shrink-0" />
          <span className="flex-1">
            {tFields("showingSaved")}{lastUpdatedTime ? ` ${tFields("lastUpdated", { time: lastUpdatedTime })}` : ""}
          </span>
          <button
            type="button"
            onClick={() => loadFieldsData()}
            className="min-h-[40px] px-4 py-2 rounded-xl bg-[#235334] text-[#FAF7EE] font-semibold text-sm hover:bg-[#1A3E27] active:scale-95 transition-all cursor-pointer"
          >
            {tFields("tryAgain")}
          </button>
        </div>
      )}

      {/* Header with Title and prominent "Add Field" button */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-white p-5 sm:p-6 rounded-3xl border border-[#DCD6C0] shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-sm font-bold text-[#235334]">
            RF
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-extrabold text-[#1B2D21]">
                {t("fieldsHeader")}
              </h1>
              {!loading && !error && (
                <span className="text-xs font-bold text-[#235334] bg-[#EAF5EB] px-2.5 py-0.5 rounded-full border border-[#A3D9A5]">
                  {tFields("registeredCount", { count: items.length })}
                </span>
              )}
            </div>
            <p className="text-xs sm:text-sm text-[#5F6E62]">
              {tFields("subtitle")}
            </p>
          </div>
        </div>

        {/* Big accessible Add Field button (at least 56px tall) */}
        <Link
          href="/fields/new"
          className="min-h-[56px] inline-flex items-center justify-center gap-2 px-6 py-3 rounded-2xl bg-[#235334] text-[#FAF7EE] font-bold text-base shadow-sm hover:bg-[#1A3E27] active:scale-95 transition-all self-stretch sm:self-auto cursor-pointer"
        >
          <span className="text-xl" aria-hidden="true">+</span>
          <span>{tFields("addField")}</span>
        </Link>
      </div>

      {/* Main Content Area */}
      {loading ? (
        // Loading State: 3 skeleton cards
        <section aria-label={tFields("loadingAria")} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-5 lg:gap-6">
          <LoadingCard />
          <LoadingCard />
          <LoadingCard />
        </section>
      ) : error ? (
        // Error State: Farmer-friendly ErrorNotice with working "Try again"
        <section aria-label={tFields("errorAria")} className="w-full">
          <ErrorNotice message={error} onRetry={loadFieldsData} />
        </section>
      ) : items.length === 0 ? (
        // Empty State: Plain card with icon, message, and Add Field button
        <section
          aria-label={tFields("emptyAria")}
          className="w-full bg-white rounded-3xl p-8 sm:p-12 border border-[#DCD6C0] shadow-sm flex flex-col items-center text-center gap-4"
        >
          <div className="w-16 h-16 rounded-3xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-2xl font-bold text-[#235334]">
            +
          </div>
          <div className="max-w-md">
            <h2 className="text-xl sm:text-2xl font-extrabold text-[#1B2D21]">
              {tFields("emptyTitle")}
            </h2>
            <p className="text-sm text-[#5F6E62] mt-1.5">
              {tFields("emptyDescription")}
            </p>
          </div>
          <Link
            href="/fields/new"
            className="min-h-[56px] mt-2 inline-flex items-center justify-center gap-2 px-8 py-3.5 rounded-2xl bg-[#235334] text-[#FAF7EE] font-bold text-base shadow-sm hover:bg-[#1A3E27] active:scale-95 transition-all cursor-pointer"
          >
            <span className="text-xl" aria-hidden="true">+</span>
            <span>{tFields("addField")}</span>
          </Link>
        </section>
      ) : (
        // Normal State: Grid of registered field cards + register another card
        <section aria-label={tFields("listAria")} className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-5 lg:gap-6">
            {items.map(({ field, conditions, conditionsError, trendData }) => (
              <FieldCard
                key={field.id}
                field={field}
                conditions={conditions}
                conditionsError={conditionsError}
                trendData={trendData}
                placeName={placeNames[field.id]}
                onEnterReading={(f) => setSelectedFieldForReading(f as BackendField)}
                onChangeLocation={(f) => handleOpenLocationModal(f)}
              />
            ))}

            {/* New field registration shortcut card */}
            <Link
              href="/fields/new"
              className="min-h-[160px] rounded-3xl border-2 border-dashed border-[#D1CAAD] bg-[#FAF7EE] hover:bg-[#F2EDDC] hover:border-[#235334] transition-all p-6 flex flex-col items-center justify-center text-center gap-2 group cursor-pointer"
            >
              <div className="w-12 h-12 rounded-2xl bg-white border border-[#DCD6C0] flex items-center justify-center text-xl font-bold text-[#235334] group-hover:scale-110 transition-transform">
                +
              </div>
              <span className="font-extrabold text-[#235334] text-base">
                {tFields("registerAnother")}
              </span>
              <span className="text-xs text-[#5F6E62]">
                {tFields("registerAnotherSubtitle")}
              </span>
            </Link>
          </div>
        </section>
      )}

      {/* Sensor advisory note */}
      <div className="p-4 rounded-2xl bg-[#EFEAD8] border border-[#D1CAAD] text-xs sm:text-sm text-[#5F6E62] flex items-center gap-3">
        <span className="font-bold text-[#235334]">{tFields("noteLabel")}</span>
        <p>{tFields("noteText")}</p>
      </div>

      {/* Manual soil moisture reading pop-up modal */}
      {selectedFieldForReading && (
        <ManualReadingModal
          field={selectedFieldForReading}
          onClose={() => setSelectedFieldForReading(null)}
          onSaved={() => handleFieldReadingSaved(selectedFieldForReading.id)}
        />
      )}

      {/* Change field location modal / bottom sheet */}
      {selectedFieldForLocation && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="location-modal-title"
          className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
        >
          <div className="w-full max-h-[90vh] rounded-t-3xl sm:rounded-3xl sm:max-w-lg bg-white p-5 sm:p-7 shadow-xl border border-[#DCD6C0] overflow-y-auto flex flex-col gap-5">
            {/* Modal header */}
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 id="location-modal-title" className="text-xl font-extrabold text-[#1B2D21]">
                  {tFields("locationModalTitle")}
                </h2>
                <p className="text-sm text-[#5F6E62] mt-1">
                  {tFields.rich("locationModalSubtitle", {
                    fieldName:
                      selectedFieldForLocation.nickname ||
                      tFields("fieldFallback", { id: selectedFieldForLocation.id }),
                    bold: (chunks) => (
                      <span className="font-semibold text-[#1B2D21]">{chunks}</span>
                    ),
                  })}
                </p>
              </div>
              <button
                type="button"
                onClick={handleCloseLocationModal}
                disabled={savingLocation}
                className="w-10 h-10 rounded-xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#5F6E62] hover:text-[#1B2D21] hover:bg-[#F2EDDC] transition-all cursor-pointer shrink-0"
                aria-label={tFields("closeDialogAria")}
              >
                <CloseIcon className="w-5 h-5" />
              </button>
            </div>

            {/* Location Picker */}
            <LocationPicker
              value={newLocation}
              onChange={(val) => {
                setNewLocation(val);
                setLocationModalError(null);
              }}
              error={locationModalError}
            />

            {/* Action buttons (>=56px tall) */}
            <div className="flex flex-col sm:flex-row gap-3 pt-2">
              <button
                type="button"
                onClick={handleSaveLocation}
                disabled={savingLocation}
                className="min-h-[56px] w-full rounded-2xl bg-[#235334] text-[#FAF7EE] font-bold text-base hover:bg-[#1A3E27] active:scale-95 disabled:opacity-50 transition-all flex items-center justify-center gap-2 cursor-pointer"
              >
                {savingLocation ? (
                  <span>{tFields("savingLocation")}</span>
                ) : (
                  <span>{tFields("saveLocation")}</span>
                )}
              </button>

              <button
                type="button"
                onClick={handleCloseLocationModal}
                disabled={savingLocation}
                className="min-h-[56px] w-full sm:w-auto sm:px-6 rounded-2xl bg-[#FAF7EE] text-[#1B2D21] font-bold text-base border border-[#DCD6C0] hover:bg-[#F2EDDC] active:scale-95 disabled:opacity-50 transition-all flex items-center justify-center cursor-pointer"
              >
                {tFields("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
