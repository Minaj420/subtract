import { useEffect, useRef, useState, type ReactNode } from "react";
import type { NormalizedAnalysis } from "../../api/analysis";
import type {
  CollectionMode,
  JobDestination,
  OutputMediaKind,
  OutputProfile,
} from "../../api/jobs";
import { DownloadIcon } from "../../components/DownloadIcon";
import { formatDuration } from "./format";
import { platformIconUrl } from "./platforms";
import { activateChoiceOnClick } from "./choiceClick";
import { CollectionSelection } from "./CollectionSelection";
import { AudioSourceSelect } from "./AudioSourceSelect";
import { OutputProfileSelect } from "./OutputProfileSelect";
import { revealRow } from "./revealRow";
import { splitVideoQualityOptions, type VideoQualityOption } from "./videoQuality";

/** Plex destination state computed by the page from the backend settings. */
export interface DestinationOptionState {
  /** Configured and passed this startup's write check (backend). */
  serverSelectable: boolean;
  /** Selectable now: server-selectable and fits the current media kind. */
  available: boolean;
}

const PLEX_DESTINATIONS = [
  { target: "plex_music", label: "Plex Music", kindHint: "Audio only" },
  { target: "plex_video", label: "Plex Videos", kindHint: "Video only" },
] as const;

interface AnalysisResultProps {
  result: NormalizedAnalysis;
  selectedVariantId: string | null;
  /** Single-video rows: Best Available plus source-supported short-edge ceilings. */
  videoQualityOptions: readonly VideoQualityOption[];
  /** Selected quality row key; rows are separate identities even for one variant. */
  selectedVideoQualityKey: string | null;
  onSelectVideoQuality: (key: string) => void;
  /** Snapshot-scoped collection selection; empty for single media. */
  selectedCollectionItemIds: readonly string[];
  /** Collection-level mode; null only for a legacy read-only preview. */
  collectionMode: CollectionMode | null;
  /** Effective single-item Audio / Video mode; null for collections. */
  singleMode: OutputMediaKind | null;
  onSelectSingleMode: (mode: OutputMediaKind) => void;
  /** Single Audio source disclosure state; collapsed by default. */
  audioSourceExpanded: boolean;
  onToggleAudioSource: () => void;
  /** Media kind the output choice applies to; null hides the output group. */
  outputKind: OutputMediaKind | null;
  outputProfile: OutputProfile;
  /** Optional collection control placed after Audio / Video, before Output format. */
  collectionQualityControl?: ReactNode;
  isCreatingJob: boolean;
  /** A pending re-analysis must not post the stale snapshot. */
  isAnalyzing: boolean;
  onSelectVariant: (variantId: string) => void;
  onToggleCollectionItem: (itemId: string) => void;
  onSelectAllCollectionItems: () => void;
  onDeselectAllCollectionItems: () => void;
  onSelectCollectionMode: (mode: CollectionMode) => void;
  onSelectOutputProfile: (profile: OutputProfile) => void;
  /** Effective destination posted with the job (App Library by default). */
  destination: JobDestination;
  destinationOptions: Record<"plex_music" | "plex_video", DestinationOptionState>;
  onSelectDestination: (destination: JobDestination) => void;
  /** Effective opt-in for an extra App Library copy (Plex destinations only). */
  libraryCopy: boolean;
  onToggleLibraryCopy: (checked: boolean) => void;
  /** Plex Music audio collection: the album folder opt-in is shown. */
  offersGroupAlbumFolder: boolean;
  /** Effective `Save selected tracks to one album folder` opt-in. */
  groupAlbumFolder: boolean;
  onToggleGroupAlbumFolder: (checked: boolean) => void;
  onDownload: () => void;
}

export function AnalysisResult({
  result,
  selectedVariantId,
  videoQualityOptions,
  selectedVideoQualityKey,
  onSelectVideoQuality,
  selectedCollectionItemIds,
  collectionMode,
  singleMode,
  onSelectSingleMode,
  audioSourceExpanded,
  onToggleAudioSource,
  outputKind,
  outputProfile,
  collectionQualityControl,
  isCreatingJob,
  isAnalyzing,
  onSelectVariant,
  onToggleCollectionItem,
  onSelectAllCollectionItems,
  onDeselectAllCollectionItems,
  onSelectCollectionMode,
  onSelectOutputProfile,
  destination,
  destinationOptions,
  onSelectDestination,
  libraryCopy,
  onToggleLibraryCopy,
  offersGroupAlbumFolder,
  groupAlbumFolder,
  onToggleGroupAlbumFolder,
  onDownload,
}: AnalysisResultProps) {
  // The `Lower` qualities disclosure is scoped to one analysis snapshot and starts closed.
  const [moreQualitiesFor, setMoreQualitiesFor] = useState<string | null>(null);
  const moreQualitiesOpen = moreQualitiesFor === result.analysis_id;
  // A cover that failed to load; its badges fall back to the title's meta row.
  const [failedThumbnailUrl, setFailedThumbnailUrl] = useState<string | null>(null);
  const thumbnailUrl =
    result.thumbnail_url && result.thumbnail_url !== failedThumbnailUrl
      ? result.thumbnail_url
      : null;
  const { primary: primaryQualities, extra: extraQualities } = splitVideoQualityOptions(videoQualityOptions);
  const selectedExtra = extraQualities.find((option) => option.key === selectedVideoQualityKey);
  // The closed list keeps its row count: a selected lower row takes the last place.
  const closedQualities = selectedExtra
    ? [...primaryQualities.slice(0, -1), selectedExtra]
    : primaryQualities;
  const visibleQualityOptions = moreQualitiesOpen ? videoQualityOptions : closedQualities;
  const hiddenQualityCount = videoQualityOptions.length - visibleQualityOptions.length;
  const qualityListRef = useRef<HTMLUListElement>(null);
  // Index of the first row the closed list did not show, fixed when it opens:
  // a later choice in the open list must not move it.
  const revealIndexRef = useRef(0);
  const toggleMoreQualities = () => {
    if (!moreQualitiesOpen) {
      revealIndexRef.current = videoQualityOptions.findIndex(
        (option) => !closedQualities.includes(option),
      );
    }
    setMoreQualitiesFor(moreQualitiesOpen ? null : result.analysis_id);
  };
  // On wide screens the open list scrolls in place, so `Lower` brings the
  // rows it revealed into view.
  useEffect(() => {
    const list = qualityListRef.current;
    const row = list?.children[revealIndexRef.current];
    if (moreQualitiesOpen && list && row instanceof HTMLElement) list.scrollTop = row.offsetTop;
  }, [moreQualitiesOpen]);
  const duration = formatDuration(result.duration_seconds);
  const platformIcon = platformIconUrl(result.detected_platform);
  const audioFormats = result.formats.filter((format) => format.kind === "audio_only");
  const isCollection = result.content_type === "collection";
  const collection = result.collection ?? null;
  // Only the analysis-window snapshot offers real selectable items; legacy
  // stored previews stay read-only and require re-analysis.
  const hasSelectableWindow =
    isCollection && collection != null && collection.selection_scope === "analysis_window";
  const selectionPending = isCreatingJob || isAnalyzing;
  const selectionReady = isCollection
    ? collectionMode != null && selectedCollectionItemIds.length > 0
    : selectedVariantId != null;

  const sourceBadges = (
    <>
      <span className="badge badge-platform">
        {platformIcon != null && (
          <img className="platform-icon" src={platformIcon} alt="" aria-hidden="true" />
        )}
        {result.detected_platform_label}
      </span>
      {isCollection && <span className="badge">Playlist</span>}
      {duration && <span className="badge">{duration}</span>}
    </>
  );

  const destinationLabelId = "destination-select-label";
  const destinationGroup = (
    <div className="setting-field" role="group" aria-labelledby={destinationLabelId}>
      <label id={destinationLabelId} htmlFor="destination-select" className="setting-label">
        Save to
      </label>
      <span className="control-frame">
        <select
          id="destination-select"
          className="setting-select"
          value={destination}
          disabled={selectionPending}
          onChange={(event) => onSelectDestination(event.target.value as JobDestination)}
        >
          <option value="app_library">App Library</option>
          {PLEX_DESTINATIONS.map(({ target, label, kindHint }) => {
            const option = destinationOptions[target];
            return (
              <option key={target} value={target} disabled={!option.available}>
                {`${label} · ${option.serverSelectable ? kindHint : "Not available — see Settings"}`}
              </option>
            );
          })}
          <option value="this_device" disabled>
            This device (coming later)
          </option>
        </select>
      </span>
      {destination !== "app_library" && (
        <label className="setting-check">
          <input
            type="checkbox"
            checked={libraryCopy}
            disabled={selectionPending}
            onChange={(event) => onToggleLibraryCopy(event.target.checked)}
          />
          Keep a copy in App Library
        </label>
      )}
      {offersGroupAlbumFolder && (
        <label className="setting-check">
          <input
            type="checkbox"
            checked={groupAlbumFolder}
            disabled={selectionPending}
            onChange={(event) => onToggleGroupAlbumFolder(event.target.checked)}
          />
          Save selected tracks to one album folder
        </label>
      )}
    </div>
  );

  // Download closes the right-hand settings column, directly under Save to.
  const downloadAction = (
    <footer className="result-download">
      <button
        type="button"
        className="button-primary"
        disabled={!selectionReady || selectionPending}
        onClick={onDownload}
      >
        <DownloadIcon />
        {isCreatingJob ? "Starting…" : "Download"}
      </button>
    </footer>
  );

  return (
    <article className="analysis-result" aria-label="Analysis result">
      {/* One result panel (UI_DIRECTION §4a): preview and output settings
          share the `02` plate and heading. DOM order is preview → source →
          output/destination → Download; CSS never reorders it. Everything
          shown is taken from the backend analysis result only. */}
      <section className="result-panel" aria-labelledby="media-output-heading">
        <header className="result-panel-header">
          <span className="result-panel-step" aria-hidden="true">
            02
          </span>
          <h2 id="media-output-heading" className="result-panel-title">
            Media Preview &amp; Output
          </h2>
        </header>
        <div className="result-panel-body result-layout" onClick={activateChoiceOnClick}>
          <section className="result-preview" aria-label="Media Preview">
            <header className="result-header">
              <div className="result-heading">
                <h3>{result.title ?? "Unknown title"}</h3>
                {(thumbnailUrl == null || result.uploader) && (
                  <div className="result-meta">
                    {thumbnailUrl == null && sourceBadges}
                    {result.uploader && <span className="meta-item">{result.uploader}</span>}
                  </div>
                )}
              </div>
              {thumbnailUrl != null && (
                <div className="result-artwork">
                  <img
                    className="result-thumb"
                    src={thumbnailUrl}
                    alt=""
                    onError={() => setFailedThumbnailUrl(thumbnailUrl)}
                  />
                  <div className="result-artwork-badges">{sourceBadges}</div>
                </div>
              )}
            </header>

            {collection != null &&
              (hasSelectableWindow ? (
                <CollectionSelection
                  collection={collection}
                  selectedItemIds={selectedCollectionItemIds}
                  disabled={selectionPending}
                  onToggleItem={onToggleCollectionItem}
                  onSelectAll={onSelectAllCollectionItems}
                  onDeselectAll={onDeselectAllCollectionItems}
                />
              ) : (
                <section className="collection-preview">
                  <h3>
                    {collection.total_items} items
                  </h3>
                  <ul>
                    {collection.preview_items.map((item) => (
                      <li key={item.source_id ?? item.position}>
                        <span className="item-position">
                          {String(item.position ?? 0).padStart(2, "0")}
                        </span>
                        <span className="item-title">{item.title ?? "Untitled"}</span>
                      </li>
                    ))}
                  </ul>
                  {collection.truncated && (
                    <p className="muted-note">Only a preview is shown.</p>
                  )}
                  <p className="muted-note">
                    This analysis predates selectable items. Re-analyze the source
                    to choose items for a collection download.
                  </p>
                </section>
              ))}
          </section>

          <section className="result-output" aria-labelledby="format-selection-heading">
            <h3 id="format-selection-heading" className="visually-hidden">
              Format &amp; Destination
            </h3>
            {hasSelectableWindow && collection != null ? (
              <section className="format-group result-settings">
                <div className="result-column">
                  <h3 className="visually-hidden">Collection output</h3>
                  <fieldset className="segmented mode-group">
                    <legend className="visually-hidden">Audio / Video</legend>
                    <label className="segmented-option">
                      <input
                        type="radio"
                        name="collection-mode"
                        value="video"
                        checked={collectionMode === "video"}
                        disabled={selectionPending}
                        onChange={() => onSelectCollectionMode("video")}
                      />
                      Video
                    </label>
                    <label className="segmented-option">
                      <input
                        type="radio"
                        name="collection-mode"
                        value="audio"
                        checked={collectionMode === "audio"}
                        disabled={selectionPending}
                        onChange={() => onSelectCollectionMode("audio")}
                      />
                      Audio
                    </label>
                  </fieldset>
                  {collectionQualityControl}
                </div>
                <div className="result-column">
                  {outputKind != null && (
                    <OutputProfileSelect
                      kind={outputKind}
                      value={outputProfile}
                      disabled={selectionPending}
                      onChange={onSelectOutputProfile}
                    />
                  )}
                  <p className="muted-note">
                    Applies to every item. With Original, file types may differ
                    between items.
                  </p>
                  {destinationGroup}
                  {downloadAction}
                </div>
              </section>
            ) : isCollection ? (
              <div className="result-settings">
                <section className="format-group result-column">
                  <h3 className="setting-label">Collection output</h3>
                  <p className="muted-note">
                    Re-analyze this source to choose items and start a collection
                    download.
                  </p>
                </section>
                <div className="result-column">
                  {destinationGroup}
                  {downloadAction}
                </div>
              </div>
            ) : (
              <div className="result-settings result-settings-single">
                <div className="result-column">
                  <fieldset className="segmented mode-group">
                    <legend className="visually-hidden">Audio / Video</legend>
                    {(["video", "audio"] as const).map((kind) => {
                      const hasSource =
                        kind === "video" ? videoQualityOptions.length > 0 : audioFormats.length > 0;
                      const checked = singleMode === kind;
                      return (
                        <label key={kind} className="segmented-option">
                          <input
                            type="radio"
                            name="single-mode"
                            value={kind}
                            checked={checked}
                            disabled={selectionPending || (!hasSource && !checked)}
                            onChange={() => onSelectSingleMode(kind)}
                          />
                          {kind === "audio" ? "Audio" : "Video"}
                        </label>
                      );
                    })}
                  </fieldset>

                  {singleMode === "audio" && audioFormats.length === 0 && (
                    <p className="muted-note">
                      {videoQualityOptions.length > 0
                        ? "This source offers no audio-only stream. Choose Video to download its video."
                        : "This source offers no audio-only stream."}
                    </p>
                  )}
                  {singleMode === "video" && videoQualityOptions.length === 0 && (
                    <p className="muted-note">This source offers no video stream.</p>
                  )}

                  {singleMode === "video" && videoQualityOptions.length > 0 && (
                    <section
                      className="format-group"
                      role="group"
                      aria-labelledby="video-formats-heading"
                    >
                      <div className="setting-heading">
                        <h3 id="video-formats-heading" className="setting-label">Video formats</h3>
                        {extraQualities.length > 0 && (
                          <button
                            type="button"
                            className="heading-toggle"
                            aria-expanded={moreQualitiesOpen}
                            aria-controls="video-quality-list"
                            onClick={toggleMoreQualities}
                          >
                            {moreQualitiesOpen ? "Less" : "Lower"}{" "}
                            <span className="visually-hidden">
                              {moreQualitiesOpen ? "(hide lower qualities)" : "qualities"}
                            </span>
                            <span aria-hidden="true">
                              {!moreQualitiesOpen && hiddenQualityCount > 0
                                ? ` [${hiddenQualityCount}]`
                                : ""}
                              {moreQualitiesOpen ? " ▴" : " ▾"}
                            </span>
                          </button>
                        )}
                      </div>
                      <ul
                        className={`quality-grid${moreQualitiesOpen ? " choice-scroll" : ""}`}
                        id="video-quality-list"
                        ref={qualityListRef}
                      >
                        {visibleQualityOptions.map((option) => {
                          const checked = selectedVideoQualityKey === option.key;
                          const sizeId = `quality-${option.key}-size`;
                          return (
                            <li key={option.key} className="format-item quality-item">
                              <label className="format-option">
                                <input
                                  type="radio"
                                  name="variant"
                                  value={option.key}
                                  checked={checked}
                                  disabled={selectionPending}
                                  aria-describedby={option.fileSize != null ? sizeId : undefined}
                                  onChange={(event) => {
                                    onSelectVideoQuality(option.key);
                                    revealRow(qualityListRef.current, event.currentTarget.closest("li"));
                                  }}
                                />
                                <span className="format-label">
                                  {option.labelPrefix && (
                                    <>
                                      <span className="quality-prefix">{option.labelPrefix}</span>{" "}
                                    </>
                                  )}
                                  {option.labelMain}
                                  {option.badge && (
                                    <>
                                      {" "}
                                      <sup className="quality-badge">{option.badge}</sup>
                                    </>
                                  )}
                                  {option.isBest && option.ceiling != null && (
                                    <>
                                      {" "}
                                      <span className="quality-best">Best</span>
                                    </>
                                  )}
                                </span>
                              </label>
                              {option.fileSize != null && (
                                <span className="badge quality-detail" id={sizeId}>{option.fileSize}</span>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </section>
                  )}

                  {singleMode === "audio" && audioFormats.length > 0 && (
                    <AudioSourceSelect
                      audioFormats={audioFormats}
                      selectedVariantId={selectedVariantId}
                      expanded={audioSourceExpanded}
                      disabled={selectionPending}
                      onToggleExpanded={onToggleAudioSource}
                      onSelectVariant={onSelectVariant}
                    />
                  )}
                </div>
                <div className="result-column">
                  {outputKind != null && (
                    <OutputProfileSelect
                      kind={outputKind}
                      value={outputProfile}
                      disabled={selectionPending}
                      onChange={onSelectOutputProfile}
                    />
                  )}
                  {destinationGroup}
                  {downloadAction}
                </div>
              </div>
            )}
          </section>
        </div>
      </section>
    </article>
  );
}
