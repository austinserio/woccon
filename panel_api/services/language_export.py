"""Write the dictionary and rules to unified JSON files, as a backup of what is in the database."""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from sqlalchemy.orm import Session

from panel_api.config import get_settings
from panel_api.services.language_snapshot import build_language_snapshot


def export_unified_json(db: Session) -> Dict[str, str]:
    """Write unified JSON backups (not the assistant runtime source when panel_db mode)."""
    settings = get_settings()
    unified_dictionary, unified_rules = build_language_snapshot(db)
    unified_dictionary["source_note"] = (
        "Exported from the control panel: community + Lawson."
    )
    if unified_rules:
        unified_rules["source_note"] = (
            "Legacy rules plus community notes from control panel."
        )

    dict_out = Path(settings.dictionary_unified_path)
    dict_out.parent.mkdir(parents=True, exist_ok=True)
    if dict_out.is_file():
        backup = dict_out.with_suffix(
            f".backup_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.json"
        )
        shutil.copy2(dict_out, backup)
    with open(dict_out, "w", encoding="utf-8") as f:
        json.dump(unified_dictionary, f, indent=2, ensure_ascii=False)

    rules_out_path = Path(settings.rules_unified_path)
    if unified_rules:
        if rules_out_path.is_file():
            backup = rules_out_path.with_suffix(
                f".backup_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.json"
            )
            shutil.copy2(rules_out_path, backup)
        with open(rules_out_path, "w", encoding="utf-8") as f:
            json.dump(unified_rules, f, indent=2, ensure_ascii=False)

    return {
        "dictionary_unified": str(dict_out),
        "rules_unified": str(rules_out_path) if unified_rules else "",
    }
