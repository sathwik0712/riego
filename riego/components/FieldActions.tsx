"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { rotateDeviceKey, updateFieldLocation } from "../lib/api";
import { clearFieldExplanationCache } from "../lib/cache";
import { BackendField } from "../lib/types";
import LocationPicker, { LocationValue } from "./LocationPicker";
import ManualReadingModal from "./ManualReadingModal";
import SensorKeyPanel from "./SensorKeyPanel";
import {
  AlertIcon,
  CloseIcon,
  EditIcon,
  KeyIcon,
  MapPinIcon,
} from "./icons";

interface FieldActionsProps {
  field: BackendField;
  placeName?: string | null;
  onReadingSaved?: () => void;
  onLocationSaved?: (placeName?: string) => void;
}

export default function FieldActions({
  field,
  placeName,
  onReadingSaved,
  onLocationSaved,
}: FieldActionsProps) {
  const tFieldCard = useTranslations("fieldCard");
  const tFields = useTranslations("fields");

  // Sensor key rotation state
  const [showConfirmKey, setShowConfirmKey] = useState(false);
  const [isRotatingKey, setIsRotatingKey] = useState(false);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);

  // Manual reading modal state
  const [showReadingModal, setShowReadingModal] = useState(false);

  // Location modal state
  const [showLocationModal, setShowLocationModal] = useState(false);
  const [newLocation, setNewLocation] = useState<LocationValue | null>(null);
  const [savingLocation, setSavingLocation] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);

  const canHaveSensorKey = Boolean(
    field.has_sensor &&
      field.device_id &&
      field.device_id.trim() &&
      field.device_id !== "null"
  );

  const handleRotateKey = async () => {
    setIsRotatingKey(true);
    setKeyError(null);
    try {
      const res = await rotateDeviceKey(field.id);
      setShowConfirmKey(false);
      if (res && res.device_key) {
        setActiveKey(res.device_key);
      } else {
        setKeyError(tFieldCard("keyError"));
      }
    } catch {
      setShowConfirmKey(false);
      setKeyError(tFieldCard("keyError"));
    } finally {
      setIsRotatingKey(false);
    }
  };

  const handleOpenLocationModal = () => {
    setShowLocationModal(true);
    setLocationError(null);

    const isPlaceholder =
      Math.abs(field.latitude - 13.0827) < 0.0001 &&
      Math.abs(field.longitude - 77.5877) < 0.0001;

    if (isPlaceholder) {
      setNewLocation(null);
    } else {
      setNewLocation({
        latitude: field.latitude,
        longitude: field.longitude,
        placeName: placeName || "",
      });
    }
  };

  const handleCloseLocationModal = () => {
    if (savingLocation) return;
    setShowLocationModal(false);
    setNewLocation(null);
    setLocationError(null);
  };

  const handleSaveLocation = async () => {
    if (
      !newLocation ||
      newLocation.latitude == null ||
      newLocation.longitude == null
    ) {
      setLocationError(tFields("selectLocationFirst"));
      return;
    }

    setSavingLocation(true);
    setLocationError(null);
    try {
      await updateFieldLocation(
        field.id,
        newLocation.latitude,
        newLocation.longitude
      );
      try {
        localStorage.removeItem("riego_dashboard_v1");
      } catch {
        // Ignore storage errors
      }
      clearFieldExplanationCache(field.id);
      setShowLocationModal(false);
      onLocationSaved?.(newLocation.placeName);
    } catch {
      setLocationError(tFields("saveLocationError"));
    } finally {
      setSavingLocation(false);
    }
  };

  return (
    <>
      <div className="flex flex-col gap-2.5 min-w-0">
        {keyError && (
          <div
            role="alert"
            className="p-3.5 rounded-2xl bg-[#FDF2F2] border border-[#FCA5A5] text-[#C53030] text-sm font-medium flex items-center gap-2 min-w-0"
          >
            <AlertIcon className="w-4 h-4 shrink-0 text-[#C53030]" />
            <span className="break-words">{keyError}</span>
          </div>
        )}

        {canHaveSensorKey && (
          <button
            type="button"
            onClick={() => {
              setKeyError(null);
              setShowConfirmKey(true);
            }}
            className="w-full min-h-[56px] rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer"
          >
            <KeyIcon className="w-5 h-5 text-[#235334] shrink-0" />
            <span>{tFieldCard("newSensorKey")}</span>
          </button>
        )}

        <button
          type="button"
          onClick={handleOpenLocationModal}
          className="w-full min-h-[56px] rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer"
        >
          <MapPinIcon className="w-5 h-5 text-[#235334] shrink-0" />
          <span>{tFieldCard("changeLocation")}</span>
        </button>

        <button
          type="button"
          onClick={() => setShowReadingModal(true)}
          className="w-full min-h-[56px] rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer"
        >
          <EditIcon className="w-5 h-5 text-[#235334] shrink-0" />
          <span>{tFieldCard("enterReading")}</span>
        </button>
      </div>

      {/* Confirmation modal for rotating sensor key */}
      {showConfirmKey && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={`confirm-key-title-${field.id}`}
          className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="w-full max-w-sm bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-xl flex flex-col gap-5 text-center">
            <p
              id={`confirm-key-title-${field.id}`}
              className="text-base sm:text-lg font-bold text-[#1B2D21]"
            >
              {tFieldCard("confirmKeyTitle")}
            </p>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setShowConfirmKey(false)}
                disabled={isRotatingKey}
                className="flex-1 min-h-[56px] rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] hover:bg-[#F2EDDC] text-[#1B2D21] font-bold text-base transition-all cursor-pointer disabled:opacity-50"
              >
                {tFieldCard("cancel")}
              </button>
              <button
                type="button"
                onClick={handleRotateKey}
                disabled={isRotatingKey}
                className="flex-1 min-h-[56px] rounded-2xl bg-[#235334] hover:bg-[#1A3E27] text-[#FAF7EE] font-bold text-base transition-all cursor-pointer disabled:opacity-50 shadow-sm"
              >
                {isRotatingKey
                  ? tFieldCard("makingKey")
                  : tFieldCard("confirmYes")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Sensor Key display panel */}
      {activeKey && (
        <SensorKeyPanel
          deviceKey={activeKey}
          onClose={() => setActiveKey(null)}
        />
      )}

      {/* Manual soil moisture reading modal */}
      {showReadingModal && (
        <ManualReadingModal
          field={field}
          onClose={() => setShowReadingModal(false)}
          onSaved={() => {
            setShowReadingModal(false);
            onReadingSaved?.();
          }}
        />
      )}

      {/* Change field location modal / bottom sheet */}
      {showLocationModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="manage-location-modal-title"
          className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
        >
          <div className="w-full max-h-[90vh] rounded-t-3xl sm:rounded-3xl sm:max-w-lg bg-white p-5 sm:p-7 shadow-xl border border-[#DCD6C0] overflow-y-auto flex flex-col gap-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2
                  id="manage-location-modal-title"
                  className="text-xl font-extrabold text-[#1B2D21]"
                >
                  {tFields("locationModalTitle")}
                </h2>
                <p className="text-sm text-[#5F6E62] mt-1">
                  {tFields.rich("locationModalSubtitle", {
                    fieldName:
                      field.nickname ||
                      tFields("fieldFallback", { id: field.id }),
                    bold: (chunks) => (
                      <span className="font-semibold text-[#1B2D21]">
                        {chunks}
                      </span>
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

            <LocationPicker
              value={newLocation}
              onChange={(val) => {
                setNewLocation(val);
                setLocationError(null);
              }}
              error={locationError}
            />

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
    </>
  );
}
