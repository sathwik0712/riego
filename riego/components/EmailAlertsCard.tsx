"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { ApiError, getFarmerEmail, saveFarmerEmail } from "../lib/api";
import ErrorNotice from "./ErrorNotice";
import { AlertIcon, CheckIcon, CloseIcon, EditIcon, MailIcon } from "./icons";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function EmailAlertsCard() {
  const t = useTranslations("emailAlerts");
  const tRoot = useTranslations();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [savedEmail, setSavedEmail] = useState<string | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [draftEmail, setDraftEmail] = useState("");
  const [saving, setSaving] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const successTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const changeBtnRef = useRef<HTMLButtonElement | null>(null);

  const clearSuccessTimer = () => {
    if (successTimerRef.current) {
      clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => clearSuccessTimer();
  }, []);

  const fetchEmail = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await getFarmerEmail();
      setSavedEmail(res.email);
      setDraftEmail(res.email ?? "");
      setIsEditing(false);
    } catch (err: unknown) {
      setLoadError(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setLoading(false);
    }
  }, [tRoot]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) {
        fetchEmail();
      }
    });
    return () => {
      cancelled = true;
    };
  }, [fetchEmail]);

  const showTemporarySuccess = (msg: string) => {
    clearSuccessTimer();
    setSuccessMsg(msg);
    successTimerRef.current = setTimeout(() => {
      setSuccessMsg(null);
    }, 5000);
  };

  const focusLater = (el: HTMLElement | null) => {
    if (!el) return;
    requestAnimationFrame(() => el.focus());
  };

  const handleStartEdit = () => {
    setDraftEmail(savedEmail ?? "");
    setErrorMsg(null);
    setSuccessMsg(null);
    setConfirmRemove(false);
    setIsEditing(true);
    requestAnimationFrame(() => inputRef.current?.focus());
  };

  const handleCancelEdit = () => {
    setDraftEmail(savedEmail ?? "");
    setErrorMsg(null);
    setIsEditing(false);
    requestAnimationFrame(() => changeBtnRef.current?.focus());
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;

    const clean = draftEmail.trim().toLowerCase();
    if (!clean || clean.length > 254 || !EMAIL_RE.test(clean)) {
      setErrorMsg(t("invalidEmail"));
      focusLater(inputRef.current);
      return;
    }

    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    setConfirmRemove(false);

    try {
      const res = await saveFarmerEmail(clean);
      setSavedEmail(res.email);
      setDraftEmail(res.email ?? "");
      setIsEditing(false);
      showTemporarySuccess(t("savedSuccess"));
      requestAnimationFrame(() => changeBtnRef.current?.focus());
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 422) {
        setErrorMsg(t("invalidEmail"));
      } else {
        setErrorMsg(
          err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
        );
      }
    } finally {
      setSaving(false);
    }
  };

  const handleRemove = async () => {
    if (saving) return;
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    try {
      const res = await saveFarmerEmail(null);
      setSavedEmail(res.email);
      setDraftEmail("");
      setIsEditing(false);
      setConfirmRemove(false);
      showTemporarySuccess(t("removedSuccess"));
      requestAnimationFrame(() => inputRef.current?.focus());
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setSaving(false);
    }
  };

  const showSavedView = !loading && !loadError && savedEmail !== null && !isEditing;
  const showFormView = !loading && !loadError && (savedEmail === null || isEditing);

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 flex-wrap min-w-0">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
            <MailIcon className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
              {t("title")}
            </h2>
            <p className="text-sm text-[#5F6E62] mt-0.5 break-words">
              {t("subtitle")}
            </p>
          </div>
        </div>

        {!loading && !loadError && (
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border shrink-0 ${
              savedEmail
                ? "bg-[#EAF5EB] text-[#1E5128] border-[#A3D9A5]"
                : "bg-[#FAF7EE] text-[#5F6E62] border-[#DCD6C0]"
            }`}
          >
            {savedEmail ? (
              <CheckIcon className="w-3.5 h-3.5 shrink-0" />
            ) : (
              <CloseIcon className="w-3.5 h-3.5 shrink-0" />
            )}
            <span>{savedEmail ? t("statusOn") : t("statusNone")}</span>
          </span>
        )}
      </div>

      {/* Loading */}
      {loading && (
        <div
          role="status"
          className="p-4 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] text-sm font-medium text-[#5F6E62] flex items-center gap-2 min-w-0"
        >
          <span
            className="w-4 h-4 rounded-full border-2 border-[#235334]/30 border-t-[#235334] motion-safe:animate-spin shrink-0"
            aria-hidden="true"
          />
          <span className="break-words">{t("loading")}</span>
        </div>
      )}

      {/* Load error */}
      {!loading && loadError && (
        <ErrorNotice message={loadError} onRetry={fetchEmail} />
      )}

      {/* SAVED state */}
      {showSavedView && (
        <>
          <div className="p-4 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] min-w-0">
            <p className="text-xs font-semibold text-[#5F6E62] break-words">
              {t("currentLabel")}
            </p>
            <p className="text-base sm:text-lg font-bold text-[#1B2D21] mt-0.5 break-all">
              {savedEmail}
            </p>
          </div>

          {!confirmRemove ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
              <button
                ref={changeBtnRef}
                type="button"
                disabled={saving}
                onClick={handleStartEdit}
                className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 border border-[#DCD6C0] text-[#235334] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <EditIcon className="w-5 h-5 shrink-0" />
                <span className="break-words">{t("changeButton")}</span>
              </button>

              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  setConfirmRemove(true);
                  setErrorMsg(null);
                  setSuccessMsg(null);
                }}
                className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#FDF2F2] active:scale-95 border border-[#DCD6C0] text-[#991B1B] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <CloseIcon className="w-5 h-5 shrink-0" />
                <span className="break-words">{t("removeButton")}</span>
              </button>
            </div>
          ) : (
            <div className="p-4 rounded-2xl bg-[#FDF2F2] border border-[#FCA5A5] flex flex-col gap-3 min-w-0">
              <p className="text-sm font-semibold text-[#991B1B] break-words">
                {t("confirmRemoveText")}
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleRemove}
                  className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#DC2626] hover:bg-[#B91C1C] active:scale-95 text-white font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60"
                >
                  <CloseIcon className="w-5 h-5 shrink-0" />
                  <span>{t("confirmRemoveYes")}</span>
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => setConfirmRemove(false)}
                  className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-white hover:bg-[#FAF7EE] border border-[#DCD6C0] text-[#1B2D21] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60"
                >
                  <span>{t("confirmRemoveCancel")}</span>
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* EMPTY or EDIT state */}
      {showFormView && (
        <form onSubmit={handleSave} noValidate className="flex flex-col gap-3 min-w-0">
          <div className="flex flex-col gap-1.5 min-w-0">
            <label
              htmlFor="farmer-email-input"
              className="text-xs sm:text-sm font-semibold text-[#5F6E62]"
            >
              {t("inputLabel")}
            </label>
            <input
              ref={inputRef}
              id="farmer-email-input"
              type="email"
              inputMode="email"
              autoComplete="email"
              maxLength={254}
              placeholder={t("inputPlaceholder")}
              value={draftEmail}
              onChange={(e) => {
                setDraftEmail(e.target.value);
                if (errorMsg) setErrorMsg(null);
              }}
              disabled={saving}
              className="min-h-[56px] h-14 w-full px-4 rounded-2xl border border-[#DCD6C0] bg-[#FAF7EE] focus:bg-white focus:border-[#235334] focus:ring-2 focus:ring-[#235334]/20 text-base text-[#1B2D21] transition-all outline-none min-w-0"
            />
          </div>

          <div
            className={`grid gap-2.5 min-w-0 ${
              isEditing && savedEmail !== null ? "grid-cols-1 sm:grid-cols-2" : "grid-cols-1"
            }`}
          >
            <button
              type="submit"
              disabled={saving}
              className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all shadow-sm cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
            >
              <CheckIcon className="w-5 h-5 shrink-0" />
              <span className="break-words">
                {saving ? t("saving") : t("saveButton")}
              </span>
            </button>

            {isEditing && savedEmail !== null && (
              <button
                type="button"
                disabled={saving}
                onClick={handleCancelEdit}
                className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 border border-[#DCD6C0] text-[#1B2D21] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <CloseIcon className="w-5 h-5 shrink-0" />
                <span className="break-words">{t("cancelButton")}</span>
              </button>
            )}
          </div>
        </form>
      )}

      {successMsg && (
        <div
          role="status"
          className="p-3.5 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-medium flex items-center gap-2 min-w-0"
        >
          <CheckIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{successMsg}</span>
        </div>
      )}

      {errorMsg && (
        <div
          role="status"
          className="p-3.5 rounded-2xl bg-[#FDF2F2] border border-[#FCA5A5] text-[#991B1B] text-sm font-medium flex items-center gap-2 min-w-0"
        >
          <AlertIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{errorMsg}</span>
        </div>
      )}
    </section>
  );
}
