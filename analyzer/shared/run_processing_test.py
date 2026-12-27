import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run_processing


def url(doc_id):
    return f"https://www.minv.sk/?sekcia=uradna-tabula&subor={doc_id}"


class SelectionTest(unittest.TestCase):
    def run_main(self, docs, dirs, env=None):
        """Spustí main() nad dočasnými dátami a vráti ID dokumentov, ktoré išli na spracovanie."""
        with tempfile.TemporaryDirectory() as tmp:
            scraped = os.path.join(tmp, "data", "scraped")
            os.makedirs(scraped)
            listing = [{"kraj": "K", "okresy": [{"nazov": "O", "dokumenty_zivotne_prostredie": [
                {"kategoria": "C", "dokumenty": docs}]}]}]
            for name in ("minv_2_documents.json", "minv_2_documents_old.json"):
                with open(os.path.join(scraped, name), "w", encoding="utf-8") as f:
                    json.dump(listing, f)
            for doc_id, files in dirs.items():
                path = os.path.join(tmp, "data", "docs", "minv", "K", "O", doc_id)
                os.makedirs(path)
                for name in files:
                    with open(os.path.join(path, name), "w", encoding="utf-8") as f:
                        f.write('{"nazov": "test"}')
            processed = []
            stub = types.ModuleType("document_processor")
            stub.process_document = lambda doc, out: processed.append(doc["url"].rsplit("=", 1)[1]) or True
            with mock.patch.object(run_processing, "script_dir", os.path.join(tmp, "analyzer")), \
                    mock.patch.dict(sys.modules, {"document_processor": stub}), \
                    mock.patch.dict(os.environ, env or {}):
                run_processing.main()
            return processed

    def doc(self, doc_id, days_old):
        datum = None if days_old is None else (datetime.now() - timedelta(days=days_old)).strftime("%Y-%m-%d")
        return {"url": url(doc_id), "datum": datum}

    def test_failed_document_is_retried_once_and_analyzed_one_is_skipped(self):
        docs = [self.doc("1", 2), self.doc("2", 2), self.doc("3", 2)]
        dirs = {"1": ["text.txt"], "2": ["text.txt", "analysis.json"]}
        self.assertEqual(self.run_main(docs, dirs), ["1", "3"])

    def test_undated_document_with_directory_is_not_retried(self):
        self.assertEqual(self.run_main([self.doc("1", None)], {"1": ["text.txt"]}), [])

    def test_age_limit_can_be_widened_by_environment(self):
        docs = [self.doc("1", 10)]
        self.assertEqual(self.run_main(docs, {}), [])
        self.assertEqual(self.run_main(docs, {}, {"MAX_DOC_AGE_DAYS": "14"}), ["1"])


if __name__ == "__main__":
    unittest.main()
