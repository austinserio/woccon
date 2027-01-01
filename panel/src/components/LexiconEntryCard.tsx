import { LexiconEntry } from "../api";
import { sourceCount } from "../utils/lexicon";
import { LexiconBadges } from "./LexiconBadges";
import { AskAbout } from "./AskAbout";
import { AttestationList } from "./AttestationList";
import { PronunciationGuide } from "./PronunciationGuide";
import { SourceCitation } from "./SourceCitation";
import { LexiconTaxonomy } from "../lexiconTaxonomy";

export function LexiconEntryCard({
  entry,
  taxonomy,
  editing,
  onEdit,
  expanded,
  onToggleExpand,
  showExpand = false,
}: {
  entry: LexiconEntry;
  taxonomy?: LexiconTaxonomy | null;
  editing?: boolean;
  onEdit?: () => void;
  expanded?: boolean;
  onToggleExpand?: () => void;
  showExpand?: boolean;
}) {
  const sources = entry.source_count ?? sourceCount(entry);
  const hasLinkedSources = (entry.variant_count ?? 0) > 0;
  const canExpand = showExpand && entry.is_base_entry && (hasLinkedSources || !!entry.citation?.short);

  return (
    <div className="tile flex-1 p-5 sm:p-6">
      <div className="flex flex-wrap items-start gap-x-4 gap-y-1">
        <div className="flex-1 min-w-0">
          <p className="break-words text-2xl font-semibold leading-snug text-woccon">{entry.woccon}</p>
          <p className="mt-0.5 text-base text-render-text">
            {entry.english}
            {entry.pos && entry.pos !== "unknown" && <span className="ml-2 text-sm text-render-subtle">{entry.pos}</span>}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5 empty:hidden">
            {entry.is_base_entry && !showExpand && (
              <span className="badge border border-water-teal/40 text-water-mint text-[10px]">Base</span>
            )}
          </div>
          {entry.pronunciation && (
            <PronunciationGuide
              pronunciation={entry.pronunciation}
              pronunciationAudioUrl={entry.pronunciation_audio_url}
              word={`${entry.woccon} (${entry.english})`}
            />
          )}
          {taxonomy && (
            <LexiconBadges
              taxonomy={taxonomy}
              teaching_unit={entry.teaching_unit}
              word_class={entry.word_class}
              lesson_band={entry.lesson_band}
            />
          )}
          <div className="flex gap-3 mt-2 flex-wrap items-center">
            {canExpand ? (
              <button type="button" onClick={onToggleExpand} aria-expanded={!!expanded} className="btn-secondary">
                {expanded ? "Hide citations" : `${sources} citation${sources === 1 ? "" : "s"}`}
              </button>
            ) : (
              <SourceCitation citation={entry.citation} />
            )}
            <AskAbout kind="word" id={entry.id} title={`${entry.woccon}, ${entry.english}`} />
            {onEdit && (
              <button
                type="button"
                onClick={onEdit}
                className="btn-ghost"
              >
                {editing ? "Close" : "Edit"}
              </button>
            )}
          </div>
          {canExpand && expanded && <AttestationList baseEntry={entry} />}
        </div>
      </div>
    </div>
  );
}
