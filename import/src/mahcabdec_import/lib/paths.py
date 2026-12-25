"""Every path of the import part, made in one place from settings.yml (import.md §I2a, §I7c).

``domains`` is a domains file or ``none``; with none, no path has the domain level:
``import/pdfs/<YYYY-MM>/<key>.<ext>``, ``import/infos/<kind>/<YYYY>.jsonl``, and on the dataset ``pdfs/<YYYY-MM>/``.
A source's file is ``<record_key>.<ext>``, ``pdf`` unless downloadinfos' ``format`` says otherwise (import.md 1.1
§I4a); its month is its ``record_date``'s. No other module joins a domain into a path.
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
    dataset: str = "dataset"

    @classmethod
    def from_settings(cls, settings: dict, import_dir: str | Path = "import") -> "Paths":
        domains = settings.get("domains", "none")
        layout = settings.get("layout", "files")
        if layout not in ("files", "zips"):
            raise SystemExit(f"settings.yml: layout must be files or zips, not {layout!r}")
        return cls(Path(import_dir), bool(domains) and domains != "none", layout,
                   str(settings.get("dataset", "dataset")))

    # -- the dataset's local copy (import.md §I2: LFS/<dataset>/, at the dataset's paths; not in git)
    @property
    def lfs(self) -> Path:
        return self.import_dir.parent / "LFS" / self.dataset.rsplit("/", 1)[-1]

    @property
    def listing(self) -> Path:
        """The dataset's own listing (layout files, §I7c), as `hf datasets ls -R --json` gives it."""
        return self.lfs / "files.json"

    @property
    def fetched(self) -> Path:
        """Files brought from the dataset to be merged with ours before a push (push_hf's crawl zips)."""
        return self.lfs / "from_dataset"

    def lfs_pdf(self, record_date: str, key: str, domain: str | None = None, ext: str = "pdf") -> Path:
        """The source in the dataset's local copy (layout files)."""
        return self.lfs / self.dataset_pdf(record_date, key, domain, ext)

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

    def month_dir(self, record_date: str, domain: str | None = None) -> Path:
        return self.pdfs.joinpath(*self._domain(domain), partition_month(record_date))

    def pdf(self, record_date: str, key: str, domain: str | None = None, ext: str = "pdf") -> Path:
        """The source's valid file here (only valid files are kept, import.md §I7 rule 4)."""
        return self.month_dir(record_date, domain) / f"{key}.{ext}"

    def pdfs_txt_line(self, record_date: str, key: str, domain: str | None = None) -> str:
        return "/".join((*self._domain(domain), partition_month(record_date), key))

    def dataset_pdf(self, record_date: str, key: str, domain: str | None = None, ext: str = "pdf") -> str:
        """The source's path on the dataset (layout ``files``), or its zip's (``zips``)."""
        month = partition_month(record_date)
        if self.layout == "zips":
            return "/".join(("pdfs", *self._domain(domain), f"{month}.zip"))
        return "/".join(("pdfs", *self._domain(domain), month, f"{key}.{ext}"))

    # -- the infos
    def info_file(self, root: Path, domain: str, kind: str, year: str) -> Path:
        return root.joinpath(*self._domain(domain or None), kind, f"{year}.jsonl")

    def info_glob(self, kind: str) -> str:
        return f"*/{kind}/*.jsonl" if self.with_domains else f"{kind}/*.jsonl"

    def info_domain(self, path: Path) -> str:
        """The domain of an info file found by ``info_glob`` ('' without domains)."""
        return path.parent.parent.name if self.with_domains else ""
