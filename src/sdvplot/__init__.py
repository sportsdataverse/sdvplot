"""Team logos, wordmarks, headshots and colors for Python plots and tables (SportsDataverse)."""

from importlib.metadata import PackageNotFoundError as _PackageNotFoundError
from importlib.metadata import version as _version

from sdvplot._bins import bin_ids, binner, cell_points, hexbin, squarebin
from sdvplot._cache import clear_cache
from sdvplot._colors import palette, team_colors
from sdvplot._court import court_coords
from sdvplot._dispatch import add_bins, add_headshots, add_logos, add_wordmarks, axis_logos
from sdvplot._errors import (
    DownloadError,
    InputError,
    IntegrityError,
    OfflineError,
    OptionalDependencyError,
    SdvplotDeprecationWarning,
    SdvplotError,
    SdvplotWarning,
    UnresolvedTeamError,
    UnsafeCachePathError,
    UnsafeDownloadError,
    UnsupportedTargetError,
)
from sdvplot._figures import check_figure, figure_record, save_figure
from sdvplot._headshots import add_athlete_id, headshot_url
from sdvplot._images import logo_image
from sdvplot._index import aliases, teams
from sdvplot._marks import logo_url, marks
from sdvplot._pitch import pitch_coords
from sdvplot._resolve import clean_names, resolve, suggest, team_factor
from sdvplot._scorecard import scorecard
from sdvplot._surface import surface
from sdvplot._table_themes import sdv_table_themes, table_theme_spec
from sdvplot._versions import versions

try:
    __version__ = _version("sdvplot")
except _PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0.0.0"

__all__ = [
    "DownloadError",
    "InputError",
    "IntegrityError",
    "OfflineError",
    "OptionalDependencyError",
    "SdvplotDeprecationWarning",
    "SdvplotError",
    "SdvplotWarning",
    "UnresolvedTeamError",
    "UnsafeCachePathError",
    "UnsafeDownloadError",
    "UnsupportedTargetError",
    "__version__",
    "add_athlete_id",
    "add_bins",
    "add_headshots",
    "add_logos",
    "add_wordmarks",
    "aliases",
    "axis_logos",
    "bin_ids",
    "binner",
    "cell_points",
    "check_figure",
    "clean_names",
    "clear_cache",
    "court_coords",
    "figure_record",
    "headshot_url",
    "hexbin",
    "logo_image",
    "logo_url",
    "marks",
    "palette",
    "pitch_coords",
    "resolve",
    "save_figure",
    "scorecard",
    "sdv_table_themes",
    "squarebin",
    "suggest",
    "surface",
    "table_theme_spec",
    "team_colors",
    "team_factor",
    "teams",
    "versions",
]
