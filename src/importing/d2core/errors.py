from src.importing.contracts import ImportSourceError

INVALID_URL = "D2C-E101"
BROWSER_CAPABILITY = "D2C-E110"
INITIALIZATION_TIMEOUT = "D2C-E111"
INTERACTIVE_ACCESS = "D2C-E112"
SIGNED_REQUEST = "D2C-E113"
MISSING_PLANNER = "D2C-E120"
PRIVATE_ACCESS = "D2C-E121"
SCHEMA_DRIFT = "D2C-E130"
CATALOG_UNAVAILABLE = "D2C-E140"
NO_USABLE_VARIANT = "D2C-E150"

UNUSABLE_VARIANT = "D2C-W102"
EQUIPMENT_JOIN = "D2C-W110"
OPTIONAL_ENTRY_JOIN = "D2C-W120"
OPTIONAL_CATALOG = "D2C-W121"
OPTIONAL_NO_OUTPUT = "D2C-W122"


class D2CoreImportError(ImportSourceError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
