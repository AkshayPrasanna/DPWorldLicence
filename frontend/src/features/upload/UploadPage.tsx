import { useUpload } from "../../api/hooks";
import { Breadcrumb } from "../../components/Breadcrumb";
import { DuplicateNotice, duplicateOf } from "../../components/DuplicateNotice";
import { Card } from "../../components/ui";
import { errorText } from "../../lib/errors";
import { paths, useRouter } from "../../lib/router";
import { UploadPanel } from "./UploadPanel";

const STEPS = [
  ["1", "Upload", "A photo or scan of the licence (JPG or PNG)."],
  ["2", "Review", "Check each value against the document and correct anything wrong."],
  ["3", "Ask", "Questions are answered only from what the document says."],
] as const;

export function UploadPage() {
  const { navigate } = useRouter();
  const upload = useUpload((state) => navigate(paths.licence(state.document.id)));
  const duplicate = duplicateOf(upload.error);

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <Breadcrumb current="Upload" />
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Upload a driving licence</h1>
        <p className="mt-1.5 text-sm text-muted">
          We read it, fill in the details for you to check, and let you ask questions about it.
        </p>
      </div>

      {duplicate && (
        <DuplicateNotice
          duplicate={duplicate}
          onOpen={(id) => navigate(paths.licence(id))}
          openLabel="Open the existing licence"
        />
      )}

      <UploadPanel
        busy={upload.isPending}
        error={upload.isError && !duplicate ? errorText(upload.error) : null}
        onFile={(file) => {
          upload.reset();
          upload.mutate(file);
        }}
      />

      <ol className="grid gap-3 sm:grid-cols-3">
        {STEPS.map(([n, title, text]) => (
          <li key={n}>
            <Card className="h-full p-4">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary-soft text-xs font-semibold text-primary-text">
                {n}
              </span>
              <p className="mt-2 text-sm font-medium text-fg">{title}</p>
              <p className="mt-0.5 text-xs text-muted">{text}</p>
            </Card>
          </li>
        ))}
      </ol>
    </div>
  );
}
