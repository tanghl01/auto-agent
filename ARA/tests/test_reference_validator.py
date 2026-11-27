from ara.tools.reference_validator import ReferenceValidator


def test_reference_validator_uses_curated_multisource_fallback_for_mlflow():
    bib = """@article{zaharia2018mlflow,
  author = {Matei Zaharia and Andrew Chen},
  title = {Accelerating the Machine Learning Lifecycle with MLflow},
  journal = {IEEE Data Engineering Bulletin},
  year = {2018}
}"""
    cfg = {"reference_validation": {"backends": ["curated"]}}

    corrected_bib, results = ReferenceValidator(cfg).validate_bib_file(bib)

    assert corrected_bib.strip() == bib
    assert len(results) == 1
    assert results[0].status == "verified"
    assert results[0].source == "curated:dblp+berkeley_pdf"
    assert "dblp.org" in results[0].url


def test_reference_validator_corrects_curated_year_and_doi():
    bib = """@article{stodden2010enabling,
  author = {Victoria Stodden},
  title = {Enabling Reproducible Research: Open Licensing for Scientific Innovation},
  journal = {International Journal of Communications Law and Policy},
  year = {2010}
}"""
    cfg = {"reference_validation": {"backends": ["curated"]}}

    corrected_bib, results = ReferenceValidator(cfg).validate_bib_file(bib)

    assert len(results) == 1
    result = results[0]
    assert result.status == "corrected"
    assert result.source == "curated:columbia_academic_commons"
    assert "Year mismatch: bib=2010, actual=2009" in result.issues
    assert "year = {2009}" in corrected_bib
    assert "doi = {10.7916/D8N01H1Z}" in corrected_bib


def test_reference_validator_crossref_backend_without_network(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "message": {
                    "items": [
                        {
                            "title": ["Reproducible Research in Computational Science"],
                            "author": [{"given": "Roger D.", "family": "Peng"}],
                            "issued": {"date-parts": [[2011]]},
                            "container-title": ["Science"],
                            "DOI": "10.1126/science.1213847",
                            "URL": "https://doi.org/10.1126/science.1213847",
                        }
                    ]
                }
            }

    def fake_get(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return FakeResponse()

    monkeypatch.setattr("ara.tools.reference_validator.httpx.get", fake_get)
    bib = """@article{peng2011reproducible,
  author = {Roger D. Peng},
  title = {Reproducible Research in Computational Science},
  journal = {Science},
  year = {2011}
}"""
    cfg = {"reference_validation": {"backends": ["crossref"], "max_search_per_ref": 3}}

    _, results = ReferenceValidator(cfg).validate_bib_file(bib)

    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.crossref.org/works"
    assert calls[0]["params"]["rows"] == 3
    assert results[0].status == "verified"
    assert results[0].source == "crossref"
    assert results[0].doi == "10.1126/science.1213847"
