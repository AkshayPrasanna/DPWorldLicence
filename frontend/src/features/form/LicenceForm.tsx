import { zodResolver } from "@hookform/resolvers/zod";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { type UseFormRegisterReturn, useFieldArray, useForm } from "react-hook-form";

import { ApiError, api } from "../../api/client";
import { useSaveRecord } from "../../api/hooks";
import type {
  ExtractionOut,
  Highlight,
  Issue,
  LicenceField,
  LicenceValues,
} from "../../api/types";
import { duplicateOf } from "../../components/DuplicateNotice";
import { CheckIcon } from "../../components/icons";
import { Badge, Banner, Button, type Tone, cx } from "../../components/ui";
import { useDebounced } from "../../lib/useDebounced";
import {
  type FormValues,
  MAX_ROWS,
  SCALAR_FIELDS,
  type ScalarName,
  formSchema,
  fromLicence,
  fromValues,
  sameValue,
  toPayload,
} from "./formModel";

/** Where the user can go next. Optional so the form can be used (and tested) on its own. */
export interface FormNav {
  onBackToList: () => void;
  onUploadAnother: () => void;
  onOpenLicence: (id: string) => void;
}

interface Props {
  documentId: string;
  extraction: ExtractionOut;
  savedValues?: LicenceValues | null;
  onHighlight: (highlight: Highlight | null) => void;
  nav?: FormNav;
}

const inputClass =
  "w-full rounded-md border border-line-strong bg-surface px-2.5 py-1.5 text-sm shadow-sm " +
  "focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary " +
  "aria-[invalid=true]:border-danger";

/** A short status pill. Where OCR located the value, the page is part of it ("Verified · p.1"). */
function statusBadge(
  field: LicenceField | undefined,
  edited: boolean,
): { tone: Tone; text: string; title: string } {
  if (edited) return { tone: "blue", text: "Edited", title: "You changed the AI reading" };
  const page = field && field.boxes.length > 0 ? ` · p.${field.page}` : "";
  switch (field?.status) {
    case "verified":
      return { tone: "green", text: `Verified${page}`, title: "Confirmed by OCR on the document" };
    case "partial":
      return {
        tone: "amber",
        text: `Partly matched${page}`,
        title: "OCR matched most of this text. Check it against the document",
      };
    case "unverified":
      return {
        tone: "amber",
        text: "Not confirmed",
        title: "OCR could not confirm this value. Check it against the document",
      };
    default:
      return { tone: "slate", text: "Not found", title: "This was not found on the document" };
  }
}

function IssueList({ issues }: { issues: Issue[] }) {
  return (
    <>
      {issues.map((issue) => (
        <p
          key={issue.code + issue.field}
          className={issue.severity === "error" ? "text-xs text-danger-text" : "text-xs text-warn-text"}
        >
          {issue.message}
        </p>
      ))}
    </>
  );
}

interface FieldRowProps {
  /** Span both columns of the card's grid. */
  wide?: boolean;
  id: string;
  label: string;
  kind: "text" | "date" | "textarea";
  registration: UseFormRegisterReturn;
  field: LicenceField | undefined;
  edited: boolean;
  formError?: string;
  issues: Issue[];
  onReset: () => void;
  onHighlight: (highlight: Highlight | null) => void;
}

function FieldRow({
  id,
  wide,
  label,
  kind,
  registration,
  field,
  edited,
  formError,
  issues,
  onReset,
  onHighlight,
}: FieldRowProps) {
  const badge = statusBadge(field, edited);
  const highlight = () =>
    field && field.boxes.length > 0 ? onHighlight({ boxes: field.boxes, label }) : undefined;
  const hasError = Boolean(formError) || issues.some((i) => i.severity === "error");
  const common = {
    id,
    "aria-invalid": hasError,
    "aria-describedby": `${id}-msg`,
    className: inputClass,
    ...registration,
    onFocus: highlight,
    onBlur: (e: React.FocusEvent<HTMLInputElement & HTMLTextAreaElement>) => {
      void registration.onBlur(e);
      onHighlight(null);
    },
  };

  return (
    <div
      className={cx("flex flex-col gap-1", wide && "sm:col-span-2")}
      onMouseEnter={highlight}
      onMouseLeave={() => onHighlight(null)}
    >
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium text-fg">
          {label}
        </label>
        <Badge tone={badge.tone} title={badge.title}>
          {badge.text}
        </Badge>
      </div>
      {kind === "textarea" ? (
        <textarea rows={3} {...common} />
      ) : (
        <input
          type="text"
          inputMode={kind === "date" ? "numeric" : undefined}
          placeholder={kind === "date" ? "YYYY-MM-DD" : undefined}
          autoComplete="off"
          {...common}
        />
      )}
      <div id={`${id}-msg`} className="flex flex-col gap-0.5">
        {formError && <p className="text-xs text-danger-text">{formError}</p>}
        <IssueList issues={issues} />
        {edited && (
          <button type="button" onClick={onReset} className="self-start text-xs text-primary-text hover:underline">
            Reset to the AI reading
          </button>
        )}
      </div>
    </div>
  );
}

export function LicenceForm({ documentId, extraction, savedValues, onHighlight, nav }: Props) {
  const aiValues = useMemo(() => fromLicence(extraction.licence), [extraction]);
  const initial = useMemo(
    () => (savedValues ? fromValues(savedValues) : aiValues),
    [savedValues, aiValues],
  );

  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: initial,
    mode: "onChange",
  });
  const classes = useFieldArray({ control: form.control, name: "vehicle_classes" });
  const others = useFieldArray({ control: form.control, name: "other_fields" });
  const save = useSaveRecord(documentId);

  useEffect(() => {
    form.reset(initial);
  }, [form, initial]);

  const values = form.watch();
  const payload = useMemo(() => toPayload(values), [values]);
  const payloadKey = JSON.stringify(payload);
  const debounced = useDebounced(payload, 400);

  // The same validator the server runs on save, so the messages here match what it enforces.
  const validation = useQuery({
    queryKey: ["validate", JSON.stringify(debounced)],
    queryFn: () => api.validate(debounced),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });
  const issues: Issue[] = validation.data ?? (savedValues ? [] : extraction.issues);
  const issuesFor = (field: string) => issues.filter((i) => i.field === field);
  const errors = issues.filter((i) => i.severity === "error");
  const warnings = issues.filter((i) => i.severity === "warning");

  const warningKey = warnings.map((w) => `${w.code}:${w.field}`).join("|");
  const [ackedKey, setAckedKey] = useState<string | null>(null);
  const acknowledged = warnings.length === 0 || ackedKey === warningKey;

  const [notice, setNotice] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<{ message: string; duplicateId?: string } | null>(null);

  // A stale "saved" message must not linger once the user edits again.
  useEffect(() => {
    setNotice(null);
    setSaveError(null);
  }, [payloadKey]);

  const settling = payloadKey !== JSON.stringify(debounced) || validation.isFetching;
  const canSave = form.formState.isValid && errors.length === 0 && acknowledged && !settling && !save.isPending;

  async function onSubmit(formValues: FormValues) {
    setSaveError(null);
    try {
      const result = await save.mutateAsync({
        values: toPayload(formValues),
        acknowledged: warnings.length > 0,
      });
      const n = result.changed_fields.length;
      setNotice(
        n === 0
          ? "Saved. Nothing was changed from the AI reading."
          : `Saved. You changed ${n} ${n === 1 ? "field" : "fields"} from the AI reading.`,
      );
    } catch (error) {
      setSaveError(
        error instanceof ApiError
          ? { message: error.message, duplicateId: duplicateOf(error)?.id }
          : { message: "Could not save. Please try again." },
      );
    }
  }

  const rowFor = (name: ScalarName, wide = false) => {
    const meta = SCALAR_FIELDS.find((f) => f.name === name)!;
    const edited = !sameValue(values[name] ?? "", aiValues[name]);
    return (
      <FieldRow
        key={name}
        id={`f-${name}`}
        wide={wide}
        label={meta.label}
        kind={meta.kind}
        registration={form.register(name)}
        field={extraction.licence[name]}
        edited={edited}
        formError={form.formState.errors[name]?.message}
        issues={issuesFor(name)}
        onReset={() => form.setValue(name, aiValues[name], { shouldDirty: true, shouldValidate: true })}
        onHighlight={onHighlight}
      />
    );
  };

  const card = "rounded-xl border border-line bg-surface shadow-sm";
  const cardTitle = "text-sm font-semibold text-fg";
  const grid = "grid gap-4 p-4 sm:grid-cols-2";

  return (
    <form
      onSubmit={form.handleSubmit(onSubmit)}
      noValidate
      aria-label="Extracted licence details"
      className="flex flex-col gap-4"
    >
      {/* On a manual-entry form no reading was attempted, and the page already explains why. */}
      {!extraction.ocr_available && extraction.model !== "none" && (
        <Banner tone="amber">
          Text recognition was unavailable, so values could not be cross-checked against the image.
        </Banner>
      )}

      <section aria-labelledby="sec-holder" className={card}>
        <h3 id="sec-holder" className={cx(cardTitle, "border-b border-line px-4 py-3")}>
          Holder
        </h3>
        <div className={grid}>
          {rowFor("full_name", true)}
          {rowFor("date_of_birth")}
          {rowFor("blood_group")}
          {rowFor("guardian_name", true)}
          {rowFor("address", true)}
        </div>
      </section>

      <section aria-labelledby="sec-licence" className={card}>
        <h3 id="sec-licence" className={cx(cardTitle, "border-b border-line px-4 py-3")}>
          Licence
        </h3>
        <div className={grid}>
          {rowFor("licence_number", true)}
          {rowFor("issuing_authority", true)}
          {rowFor("date_of_issue")}
          {rowFor("date_of_expiry")}
          {rowFor("restrictions", true)}
        </div>
      </section>

      <section aria-labelledby="sec-classes" className={card}>
        <div className="flex items-center justify-between border-b border-line px-4 py-2">
          <h3 id="sec-classes" className={cardTitle}>
            Vehicle / class of licence
          </h3>
          <Button
            variant="ghost"
            disabled={classes.fields.length >= MAX_ROWS}
            onClick={() => classes.append({ code: "", issue_date: "", valid_till: "", note: "" })}
          >
            + Add class
          </Button>
        </div>
        <div className="flex flex-col gap-3 p-4">
          <IssueList issues={issuesFor("vehicle_classes")} />
          {classes.fields.length === 0 && (
            <p className="text-sm text-muted">No vehicle class was found.</p>
          )}
          {classes.fields.map((row, i) => {
            const ai = extraction.licence.vehicle_classes[i];
            const codeEdited = !sameValue(
              values.vehicle_classes?.[i]?.code ?? "",
              aiValues.vehicle_classes[i]?.code ?? "",
            );
            const codeBadge = statusBadge(ai?.code, codeEdited);
            const rowErrors = form.formState.errors.vehicle_classes?.[i];
            const rowIssues = (attr: string) => issuesFor(`vehicle_classes[${i}].${attr}`);
            return (
              <fieldset key={row.id} className="rounded-lg border border-line bg-surface-2 p-3">
                <legend className="px-1 text-xs text-muted">Class {i + 1}</legend>
                <div
                  className="grid grid-cols-2 gap-3"
                  onMouseEnter={() =>
                    ai?.code.boxes.length && onHighlight({ boxes: ai.code.boxes, label: "Class" })
                  }
                  onMouseLeave={() => onHighlight(null)}
                >
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center justify-between">
                      <label htmlFor={`cls-${i}-code`} className="text-xs font-medium text-muted">
                        Class
                      </label>
                      <Badge tone={codeBadge.tone} title={codeBadge.title}>
                        {codeBadge.text}
                      </Badge>
                    </div>
                    <input
                      id={`cls-${i}-code`}
                      className={inputClass}
                      {...form.register(`vehicle_classes.${i}.code`)}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`cls-${i}-note`} className="text-xs font-medium text-muted">
                      Note (e.g. NT)
                    </label>
                    <input
                      id={`cls-${i}-note`}
                      className={inputClass}
                      {...form.register(`vehicle_classes.${i}.note`)}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`cls-${i}-issue`} className="text-xs font-medium text-muted">
                      Issued
                    </label>
                    <input
                      id={`cls-${i}-issue`}
                      placeholder="YYYY-MM-DD"
                      aria-invalid={
                        Boolean(rowErrors?.issue_date) ||
                        rowIssues("issue_date").some((x) => x.severity === "error")
                      }
                      className={inputClass}
                      {...form.register(`vehicle_classes.${i}.issue_date`)}
                    />
                    {rowErrors?.issue_date && (
                      <p className="text-xs text-danger-text">{rowErrors.issue_date.message}</p>
                    )}
                    <IssueList issues={rowIssues("issue_date")} />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`cls-${i}-till`} className="text-xs font-medium text-muted">
                      Valid till
                    </label>
                    <input
                      id={`cls-${i}-till`}
                      placeholder="YYYY-MM-DD"
                      aria-invalid={
                        Boolean(rowErrors?.valid_till) ||
                        rowIssues("valid_till").some((x) => x.severity === "error")
                      }
                      className={inputClass}
                      {...form.register(`vehicle_classes.${i}.valid_till`)}
                    />
                    {rowErrors?.valid_till && (
                      <p className="text-xs text-danger-text">{rowErrors.valid_till.message}</p>
                    )}
                    <IssueList issues={rowIssues("valid_till")} />
                  </div>
                </div>
                <div className="mt-2 text-right">
                  <Button
                    variant="ghost"
                    aria-label={`Remove class ${i + 1}`}
                    onClick={() => classes.remove(i)}
                  >
                    Remove
                  </Button>
                </div>
              </fieldset>
            );
          })}
        </div>
      </section>

      <section aria-labelledby="sec-other" className={card}>
        <div className="flex items-center justify-between border-b border-line px-4 py-2">
          <h3 id="sec-other" className={cardTitle}>
            Other details
          </h3>
          <Button
            variant="ghost"
            disabled={others.fields.length >= MAX_ROWS}
            onClick={() => others.append({ label: "", value: "" })}
          >
            + Add other detail
          </Button>
        </div>
        <div className="flex flex-col gap-3 p-4">
          {others.fields.length === 0 && (
            <p className="text-sm text-muted">
              Nothing else was found on the licence. Add anything extra it shows.
            </p>
          )}
          {others.fields.map((row, i) => {
            const ai = extraction.licence.other_fields[i]?.field;
            const err = form.formState.errors.other_fields?.[i];
            return (
              <div
                key={row.id}
                className="grid grid-cols-[1fr_1fr_auto] items-end gap-2"
                onMouseEnter={() =>
                  ai?.boxes.length &&
                  onHighlight({ boxes: ai.boxes, label: values.other_fields?.[i]?.label })
                }
                onMouseLeave={() => onHighlight(null)}
              >
                <div className="flex flex-col gap-1">
                  <label htmlFor={`oth-${i}-label`} className="text-xs font-medium text-muted">
                    Label
                  </label>
                  <input
                    id={`oth-${i}-label`}
                    className={inputClass}
                    {...form.register(`other_fields.${i}.label`)}
                  />
                  {err?.label && <p className="text-xs text-danger-text">{err.label.message}</p>}
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={`oth-${i}-value`} className="text-xs font-medium text-muted">
                    Value
                  </label>
                  <input
                    id={`oth-${i}-value`}
                    className={inputClass}
                    {...form.register(`other_fields.${i}.value`)}
                  />
                </div>
                <Button
                  variant="ghost"
                  aria-label={`Remove ${values.other_fields?.[i]?.label || "item"} ${i + 1}`}
                  onClick={() => others.remove(i)}
                >
                  Remove
                </Button>
              </div>
            );
          })}
        </div>
      </section>

      {/*
        One sticky panel holds everything the user needs to act on, so a message about why Save
        is disabled (or why it failed) is never hidden below the fold of a long form.
      */}
      <div className="sticky bottom-3 z-10 flex flex-col gap-2 rounded-xl border border-line bg-surface/95 p-3 shadow-lg backdrop-blur">
        {warnings.length > 0 && errors.length === 0 && (
          <Banner tone="amber" className="max-h-40 overflow-y-auto">
            <p className="font-medium">Please review before saving</p>
            <ul className="my-1 list-disc pl-5">
              {warnings.map((w) => (
                <li key={w.code + w.field}>{w.message}</li>
              ))}
            </ul>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={acknowledged}
                onChange={(e) => setAckedKey(e.target.checked ? warningKey : null)}
              />
              I have reviewed these and want to save anyway
            </label>
          </Banner>
        )}
        {errors.length > 0 && (
          <Banner tone="red" role="alert" className="max-h-32 overflow-y-auto">
            Fix {errors.length === 1 ? "this problem" : `these ${errors.length} problems`} to save:{" "}
            {errors.map((e) => e.message).join(" ")}
          </Banner>
        )}
        {saveError && (
          <Banner tone={saveError.duplicateId ? "amber" : "red"} role="alert">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{saveError.message}</span>
              {saveError.duplicateId && nav && (
                <Button onClick={() => nav.onOpenLicence(saveError.duplicateId as string)}>
                  Open the other licence
                </Button>
              )}
            </div>
          </Banner>
        )}

        <div className="flex flex-wrap items-center gap-3 px-1">
          <Button type="submit" variant="primary" disabled={!canSave}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
          {notice ? (
            <>
              <p role="status" className="flex items-center gap-1.5 text-sm font-medium text-success-text">
                <CheckIcon /> {notice}
              </p>
              {nav && (
                <span className="ml-auto flex flex-wrap gap-2">
                  <Button onClick={nav.onBackToList}>Back to all licences</Button>
                  <Button onClick={nav.onUploadAnother}>Upload another</Button>
                </span>
              )}
            </>
          ) : (
            <p className="min-w-0 flex-1 basis-48 text-xs text-muted">
              Check each value against the document, correct anything that is wrong, then save.
            </p>
          )}
        </div>
      </div>
    </form>
  );
}
