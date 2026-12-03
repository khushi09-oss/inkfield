import { ACCEPTED_TYPES } from "./api/documents";

type Props = { uploading: boolean; onFiles: (files: File[]) => void };

export function UploadButton({ uploading, onFiles }: Props) {
  return (
    <label className={uploading ? "button primary busy" : "button primary"}>
      <span aria-hidden="true">{uploading ? "Uploading…" : "Upload"}</span>
      <input
        type="file"
        aria-label="Upload a document"
        accept={ACCEPTED_TYPES.join(",")}
        disabled={uploading}
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = ""; // So the same file can be chosen again.
          onFiles(files);
        }}
      />
    </label>
  );
}
