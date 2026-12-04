"""Every path of the import part, made in one place from settings.yml (IMPORT_SPEC.md §I2a, §I7c).

``domains`` is a domains file or ``none``; with none, no path has the domain level:
``import/pdfs/<YYYY-MM>/<key>.pdf``, ``import/infos/<kind>/<YYYY>.jsonl``, and on the dataset ``pdfs/<YYYY-MM>/``.
No other module joins a domain into a path.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mahcabdec_import.lib.infos import UNKNOWN, partition_month


@dataclass(frozen=True)
class Paths:
    import_dir: Path
    with_domains: bool
    layout: str = "files"

    @classmethod
    def from_settings(cls, settings: dict, import_dir: str | Path = "import") -> "Paths":
        domains = settings.get("domains", "none")
        layout = settings.get("layout", "files")
        if layout not in ("files", "zips"):
            raise SystemExit(f"settings.yml: layout must be files or zips, not {layout!r}")
        return cls(Path(import_dir), bool(domains) and domains != "none", layout)

    # -- the folders
    @property
    def config(self) -> Path:
        return self.import_dir / "config"

    @property
    def infos(self) -> Path:
        return self.import_dir / "infos"

    @property
    def pdfs(self) -> Path:
        return self.import_dir / "pdfs"

    @property
    def crawl(self) -> Path:
        return self.import_dir / "crawl"

    @property
    def logs(self) -> Path:
        return self.import_dir / "logs"

    @property
    def pdfs_txt(self) -> Path:
        return self.import_dir / "pdfs.txt"

    # -- one source
    def _domain(self, domain: str | None) -> tuple[str, ...]:
        if not self.with_domains:
            if domain:
                raise ValueError(f"a domain ({domain!r}) given in a repository without domains")
            return ()
        return (domain or UNKNOWN,)

    def month_dir(self, listed_date: str, domain: str | None = None) -> Path:
        return self.pdfs.joinpath(*self._domain(domain), partition_month(listed_date))

    def pdf(self, listed_date: str, key: str, domain: str | None = None) -> Path:
        """The valid PDF here."""
        return self.month_dir(listed_date, domain) / f"{key}.pdf"

    def invalid_pdf(self, listed_date: str, key: str, domain: str | None = None) -> Path:
        """An empty or corrupt file, kept for archive.org only (IMPORT_SPEC.md §I7 rule 4)."""
        return self.month_dir(listed_date, domain) / f"{key}.invalid.pdf"

    def pdfs_txt_line(self, listed_date: str, key: str, domain: str | None = None) -> str:
        return "/".join((*self._domain(domain), partition_month(listed_date), key))

    def dataset_pdf(self, listed_date: str, key: str, domain: str | None = None) -> str:
        """The source's path on the dataset (layout ``files``), or its zip's (``zips``)."""
        month = partition_month(listed_date)
        if self.layout == "zips":
            return "/".join(("pdfs", *self._domain(domain), f"{month}.zip"))
        return "/".join(("pdfs", *self._domain(domain), month, f"{key}.pdf"))

    # -- the infos
    def info_file(self, root: Path, domain: str, kind: str, year: str) -> Path:
        return root.joinpath(*self._domain(domain or None), kind, f"{year}.jsonl")

    def info_glob(self, kind: str) -> str:
        return f"*/{kind}/*.jsonl" if self.with_domains else f"{kind}/*.jsonl"

    def info_domain(self, path: Path) -> str:
        """The domain of an info file found by ``info_glob`` ('' without domains)."""
        return path.parent.parent.name if self.with_domains else ""
