"""Post-submission processing. Phase 3 plugs AI analysis and report generation in here."""
import logging

log = logging.getLogger(__name__)


def enqueue_analysis(audit_id):
    log.info("analysis queued for audit %s (AI pipeline arrives in Phase 3)", audit_id)
