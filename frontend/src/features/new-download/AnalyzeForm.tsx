interface AnalyzeFormProps {
  url: string;
  isPending: boolean;
  onUrlChange: (url: string) => void;
  onSubmit: () => void;
}

export function AnalyzeForm({ url, isPending, onUrlChange, onSubmit }: AnalyzeFormProps) {
  return (
    <form
      className="analyze-form"
      aria-labelledby="add-media-heading"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <header className="analyze-form-header">
        <span className="analyze-form-step" aria-hidden="true">
          01
        </span>
        <div className="analyze-form-heading">
          <h2 id="add-media-heading">Add Media</h2>
        </div>
      </header>
      <div className="analyze-form-controls">
        <div className="field">
          <label htmlFor="url">URL</label>
          <span className="control-frame">
            <input
              id="url"
              type="url"
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              placeholder="https://…"
              value={url}
              onChange={(event) => onUrlChange(event.target.value)}
              // A click on a non-empty field selects the whole text so a pasted
              // link replaces it. Selection only: it never starts an analysis.
              onClick={(event) => {
                if (event.currentTarget.value.length > 0) {
                  event.currentTarget.select();
                }
              }}
            />
          </span>
        </div>
        <div className="form-actions">
          <button type="submit" className="button-primary" disabled={isPending || url.trim().length === 0}>
            {isPending ? "Analyzing…" : "Analyze"}
            {!isPending && (
              <svg className="analyze-arrow" viewBox="0 0 10 16" aria-hidden="true" focusable="false">
                <path d="M1 1h4l4 7-4 7H1l4-7z" fill="currentColor" />
              </svg>
            )}
          </button>
        </div>
      </div>
    </form>
  );
}
