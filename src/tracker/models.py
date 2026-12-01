from dataclasses import dataclass, field


@dataclass
class ImportResult:
    status: str
    imported: int = 0
    errors: list[str] = field(default_factory=list)
