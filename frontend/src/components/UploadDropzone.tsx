import { useRef, useState } from "react";
import { FileArchive, FileCode2, Upload, X } from "lucide-react";

interface UploadDropzoneProps {
  accept: string;
  label: string;
  description: string;
  file: File | null;
  onSelect: (file: File | null) => void;
  kind: "python" | "zip";
}

export function UploadDropzone({
  accept,
  label,
  description,
  file,
  onSelect,
  kind,
}: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const Icon = kind === "zip" ? FileArchive : FileCode2;

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0];
    if (dropped) {
      onSelect(dropped);
    }
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
      className={`cursor-pointer rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
        dragging
          ? "border-accent bg-accent-muted"
          : "border-border bg-canvas/60 hover:border-slate-500 hover:bg-canvas"
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => onSelect(e.target.files?.[0] ?? null)}
      />

      {file ? (
        <div
          className="mx-auto flex max-w-md items-center justify-between gap-3 rounded-md border border-border bg-elevated px-4 py-3 text-left"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex min-w-0 items-center gap-3">
            <Icon className="h-5 w-5 shrink-0 text-accent" />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-slate-100">{file.name}</p>
              <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(1)} KB</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onSelect(null)}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            aria-label="Remove selected file"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : (
        <div className="flex flex-col items-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-border bg-elevated text-slate-300">
            <Upload className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-medium text-slate-200">{label}</p>
          <p className="mt-1 text-xs text-slate-500">{description}</p>
        </div>
      )}
    </div>
  );
}
