import { labelFor, Taxonomy } from "../taxonomy";

export function RuleBadges({
  taxonomy,
  grammar_domain,
  pos_tag,
  construction_type,
  grammar_lineage,
}: {
  taxonomy: Taxonomy;
  grammar_domain?: string | null;
  pos_tag?: string | null;
  construction_type?: string | null;
  grammar_lineage?: string | null;
}) {
  const items: { label: string; variant: "domain" | "pos" | "construction" | "lineage" }[] = [];
  if (grammar_lineage && taxonomy.grammar_lineages?.length) {
    items.push({
      label: labelFor(taxonomy.grammar_lineages, grammar_lineage),
      variant: "lineage",
    });
  }
  if (grammar_domain) {
    items.push({
      label: labelFor(taxonomy.grammar_domains, grammar_domain),
      variant: "domain",
    });
  }
  if (pos_tag && pos_tag !== "na" && pos_tag !== "multi") {
    items.push({ label: labelFor(taxonomy.pos_tags, pos_tag), variant: "pos" });
  }
  if (construction_type && construction_type !== "na") {
    items.push({
      label: labelFor(taxonomy.construction_types, construction_type),
      variant: "construction",
    });
  }
  if (!items.length) return null;
  const styles = {
    domain: "bg-water-blue/10 text-water-blue border-water-blue/35",
    pos: "bg-water-sky/10 text-water-sky border-water-sky/30",
    construction: "bg-water-teal/15 text-water-mint border-water-teal/40",
    lineage: "bg-water-deep/40 text-water-ice border-water-sky/45",
  };
  return (
    <div className="flex flex-wrap gap-1.5 mt-2">
      {items.map((item) => (
        <span
          key={item.label}
          className={`badge border text-[10px] uppercase tracking-wide ${styles[item.variant]}`}
        >
          {item.label}
        </span>
      ))}
    </div>
  );
}
