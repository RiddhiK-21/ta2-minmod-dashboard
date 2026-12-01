import dash
from dash import html, callback, dcc
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output, State
from dash_ag_grid import AgGrid

from components import stats_card
from geochem import api
from logger_config import logger


dash.register_page(__name__, path="/byproduct", name="By-Product Data")

DEFAULT_COL_DEF = {"resizable": True, "sortable": True, "filter": True}
GRID_STYLE = {"width": "100%", "height": "50vh"}
HIDDEN = {"display": "none"}
MIN_MEDIAN_HELP_NONE = "Select a commodity first."

layout = html.Div(
    [
        dcc.Location(id="url-byproduct", refresh=True),
        # selections live in stores because the grids are not always in the layout
        dcc.Store(id="bp-selected-paper"),
        dcc.Store(id="bp-selected-deposit"),
        dbc.Row(
            [
                dbc.Col(
                    [
                        dbc.Label("Commodity"),
                        dbc.Spinner(
                            dcc.Dropdown(
                                id="bp-commodity",
                                options=[],
                                placeholder="Search Commodity",
                            ),
                        ),
                    ],
                    width=3,
                ),
                dbc.Col(
                    [
                        dbc.Label("Country"),
                        dcc.Dropdown(
                            id="bp-country",
                            options=[],
                            placeholder="Search Country",
                        ),
                    ],
                    width=3,
                ),
                dbc.Col(
                    [
                        dbc.Label("Deposit Type"),
                        dcc.Dropdown(
                            id="bp-deposit-type",
                            options=[],
                            placeholder="Search Deposit Type",
                        ),
                    ],
                    width=3,
                ),
                dbc.Col(
                    [
                        dbc.Label("Min. Median (ppm)"),
                        # disabled inputs get no hover events, so the tooltip
                        # targets this wrapper
                        html.Div(
                            dbc.Input(
                                id="bp-min-median",
                                type="number",
                                min=0,
                                step="any",
                                debounce=True,
                                disabled=True,
                                placeholder="No minimum",
                            ),
                            id="bp-min-median-wrap",
                        ),
                        # shown only while the box is disabled
                        dbc.Tooltip(
                            MIN_MEDIAN_HELP_NONE,
                            id="bp-min-median-tooltip",
                            target="bp-min-median-wrap",
                            placement="bottom",
                        ),
                    ],
                    width=3,
                ),
            ]
        ),
        # error when the commodity list can't load
        html.Div(id="bp-commodity-alert", className="mt-2"),
        # sections are hidden, not removed, so the BDL switch keeps its state
        html.Div(
            [
                html.Br(),
                html.H5("Papers"),
                dbc.Row(
                    dbc.Spinner(
                        html.Div(id="bp-papers-results"),
                        color="primary",
                        type="border",
                        size="lg",
                    )
                ),
            ],
            id="bp-papers-section",
            style=HIDDEN,
        ),
        html.Div(
            [
                html.Br(),
                html.H5("Deposits"),
                dbc.Row(
                    dbc.Spinner(
                        html.Div(id="bp-deposits-results"),
                        color="primary",
                        type="border",
                        size="lg",
                    )
                ),
            ],
            id="bp-deposits-section",
            style=HIDDEN,
        ),
        html.Div(
            [
                html.Br(),
                html.H5(
                    [
                        "Grade Summary ",
                        html.I(
                            id="bp-summary-info",
                            className="fas fa-info-circle text-muted",
                            style={"fontSize": "0.8em", "cursor": "help"},
                        ),
                    ]
                ),
                dbc.Tooltip(
                    "Grade summary is always calculated from readings above the "
                    "detection limit.",
                    target="bp-summary-info",
                    placement="right",
                ),
                dbc.Row(
                    dbc.Spinner(
                        html.Div(id="bp-summary-results"),
                        color="primary",
                        type="border",
                        size="lg",
                    )
                ),
                html.Br(),
                # outside the results div so it survives grid rebuilds
                dbc.Row(
                    [
                        dbc.Col(html.H5("Samples"), width="auto"),
                        dbc.Col(
                            dbc.Switch(
                                id="bp-include-bdl",
                                label="Include below-detection readings",
                                value=True,
                            ),
                            className="d-flex justify-content-end",
                        ),
                    ],
                    align="center",
                ),
                dbc.Row(
                    dbc.Spinner(
                        html.Div(id="bp-samples-results"),
                        color="primary",
                        type="border",
                        size="lg",
                    )
                ),
            ],
            id="bp-samples-section",
            style=HIDDEN,
        ),
    ],
    style={"margin": "20px"},
)


def no_results_alert():
    return dbc.Alert("No results found.", color="danger")


def error_alert(exc):
    """Query failed, as opposed to no results."""
    return dbc.Alert(
        [html.Strong("GeoChem data unavailable. "), str(exc)], color="danger"
    )


def element_names(symbols):
    return ", ".join(api.element_name(s) for s in symbols)


def is_group(commodity):
    return len(api.expand(commodity)) > 1


def build_papers_grid(papers, grouped=False):
    rows = []
    for p in papers:
        row = dict(p)
        row["doi_link"] = f"[{p['doi']}](https://doi.org/{p['doi']})" if p.get("doi") else None
        row["elements_text"] = element_names(p["elements"])
        rows.append(row)

    column_defs = [
        {"headerName": "Title", "field": "title"},
        {"headerName": "Journal", "field": "journal"},
        {"headerName": "Year", "field": "year"},
        {
            "headerName": "DOI",
            "field": "doi_link",
            "cellRenderer": "markdown",
            "cellRendererParams": {"linkTarget": "_blank"},
        },
    ]
    # a group matches each paper on some of its elements
    if grouped:
        column_defs.append({"headerName": "Elements", "field": "elements_text"})
    return AgGrid(
        id="bp-papers-grid",
        style=GRID_STYLE,
        columnDefs=column_defs,
        rowData=rows,
        columnSize="responsiveSizeToFit",
        defaultColDef=DEFAULT_COL_DEF,
        dashGridOptions={
            "rowSelection": "single",
            "pagination": True,
            "paginationPageSize": 20,
            "suppressFieldDotNotation": True,
            "enableCellTextSelection": True,
            "getRowId": {"function": "params.data.paper_id"},
        },
    )


def build_deposits_grid(deposits, grouped=False, medians=None):
    rows = [{**d, "elements_text": element_names(d["elements"])} for d in deposits]
    column_defs = [
        {"headerName": "Deposit Name", "field": "deposit_name"},
        {"headerName": "Country", "field": "country"},
        {"headerName": "State", "field": "state"},
        {"headerName": "Deposit Type", "field": "deposit_type_text"},
        {"headerName": "Confidence", "field": "deposit_type_confidence"},
    ]
    if grouped:
        column_defs.append({"headerName": "Elements", "field": "elements_text"})
    # medians come with the minimum median filter
    if medians:
        for row in rows:
            median = medians.get(row["site_id"])
            row["median"] = None if median is None else round(median, 3)
        column_defs.append({"headerName": "Median (ppm)", "field": "median"})
    return AgGrid(
        id="bp-deposits-grid",
        style=GRID_STYLE,
        columnDefs=column_defs,
        rowData=rows,
        columnSize="responsiveSizeToFit",
        defaultColDef=DEFAULT_COL_DEF,
        dashGridOptions={
            "rowSelection": "single",
            "pagination": True,
            "paginationPageSize": 20,
            "suppressFieldDotNotation": True,
            "enableCellTextSelection": True,
            "getRowId": {"function": "params.data.site_id"},
        },
    )


def build_samples_grid(samples, grouped=False):
    # a shared unit goes in the header, otherwise a Unit column
    unit = api.common_unit(samples)
    has_units = any(s.get("grade_unit") for s in samples)
    grade_columns = [
        {"headerName": f"Grade ({unit})" if unit else "Grade", "field": "grade"}
    ]
    if has_units and not unit:
        grade_columns.append({"headerName": "Unit", "field": "grade_unit"})

    rows = [{**s, "element_name": api.element_name(s["element"])} for s in samples]
    element_columns = [{"headerName": "Element", "field": "element_name"}] if grouped else []
    column_defs = [
        {"headerName": "Sample ID", "field": "sample_id"},
        {"headerName": "Sample Name", "field": "sample_name"},
        {"headerName": "Sample Mineral", "field": "mineral"},
        {"headerName": "Analysis ID", "field": "analysis_id"},
        *element_columns,
        *grade_columns,
        {"headerName": "Method", "field": "analytical_method"},
    ]
    return AgGrid(
        id="bp-samples-grid",
        style=GRID_STYLE,
        columnDefs=column_defs,
        rowData=rows,
        columnSize="responsiveSizeToFit",
        defaultColDef=DEFAULT_COL_DEF,
        dashGridOptions={
            "pagination": True,
            "paginationPageSize": 20,
            "suppressFieldDotNotation": True,
            "enableCellTextSelection": True,
            "getRowId": {"function": "params.data.measurement_id"},
        },
    )


def build_grade_summary(stats, deposit_name=None, mixed_units=None):
    commodity = api.commodity_label(stats["commodity"])
    heading = f"{commodity} — {deposit_name}" if deposit_name else commodity

    if mixed_units:
        units = ", ".join(sorted(u or "unknown" for u in mixed_units))
        return html.Div(
            [
                html.H5(heading),
                dbc.Alert(
                    f"Grade units differ at this deposit ({units}); summary not calculated.",
                    color="warning",
                ),
            ]
        )

    if stats["count"] == 0:
        return html.Div(
            [
                html.H5(heading),
                dbc.Alert(
                    f"No numeric grade data available for {commodity} at this deposit.",
                    color="danger",
                ),
            ]
        )

    return html.Div(
        [
            html.H5(heading),
            dbc.Row(
                [
                    dbc.Col(stats_card("Min", round(stats["min"], 3)), width=3),
                    dbc.Col(stats_card("Max", round(stats["max"], 3)), width=3),
                    dbc.Col(stats_card("Avg", round(stats["avg"], 3)), width=3),
                    dbc.Col(stats_card("Median", round(stats["median"], 3)), width=3),
                ]
            ),
        ]
    )


def build_group_summary(samples, commodity, deposit_name=None):
    """One summary row per element of the group."""
    heading = f"{commodity} — {deposit_name}" if deposit_name else commodity

    def fmt(value):
        return "—" if value is None else round(value, 3)

    body = []
    mixed = []
    for element in api.expand(commodity):
        element_samples = [s for s in samples if s["element"] == element]
        if not element_samples:
            continue
        units = {s.get("grade_unit") for s in api.detected_only(element_samples)}
        name = api.commodity_label(element)
        if len(units) > 1:
            mixed.append(f"{name}: {', '.join(sorted(u or 'unknown' for u in units))}")
            continue
        stats = api.summarize_grades(element_samples, element)
        body.append(
            html.Tr(
                [html.Td(name), html.Td(stats["count"])]
                + [html.Td(fmt(stats[k])) for k in ("min", "max", "avg", "median")]
            )
        )

    header = html.Thead(
        html.Tr([html.Th(h) for h in ("Element", "Count", "Min", "Max", "Avg", "Median")])
    )
    children = [html.H5(heading)]
    if not body and not mixed:
        children.append(
            dbc.Alert(
                f"No numeric grade data available for {commodity} at this deposit.",
                color="danger",
            )
        )
    if body:
        children.append(dbc.Table([header, html.Tbody(body)], bordered=True, size="sm"))
    if mixed:
        children.append(
            dbc.Alert(
                "Grade units differ at this deposit, so no summary for "
                + "; ".join(mixed) + ".",
                color="warning",
            )
        )
    return html.Div(children)


def section_style(visible):
    return {} if visible else HIDDEN


def min_median_help(commodity, default):
    """Why the minimum median box is disabled; None when `default` is set."""
    if not commodity:
        return MIN_MEDIAN_HELP_NONE
    if is_group(commodity):
        return "The minimum median filter applies to single elements, not the PGE/REE groups."
    if default is None:
        name = api.element_name(commodity)
        return f"No minimum median value is set for {name} yet, so this filter is unavailable."
    return None


@callback(
    Output("bp-papers-section", "style"),
    Output("bp-deposits-section", "style"),
    Output("bp-samples-section", "style"),
    Input("bp-commodity", "value"),
    Input("bp-country", "value"),
    Input("bp-deposit-type", "value"),
    Input("bp-min-median", "value"),
    Input("bp-selected-paper", "data"),
    Input("bp-selected-deposit", "data"),
)
def bp_show_sections(commodity, country, deposit_type, min_median, paper, deposit):
    # hide sections below a changed selection right away; the data
    # callbacks clear the stores later
    trigger = dash.ctx.triggered_id
    if trigger in ("bp-commodity", "bp-country", "bp-deposit-type", "bp-min-median"):
        paper = deposit = None
    elif trigger == "bp-selected-paper":
        deposit = None
    return (
        section_style(commodity),
        section_style(commodity and paper),
        section_style(commodity and paper and deposit),
    )


@callback(
    Output("bp-commodity", "options"),
    Output("bp-commodity-alert", "children"),
    Input("url-byproduct", "pathname"),
)
def bp_load_commodities(pathname):
    # must not raise, or the whole page fails to render
    try:
        return api.get_commodities(), None
    except api.GeochemAPIError as exc:
        logger.exception("Could not load GeoChem commodities")
        return [], error_alert(exc)


@callback(
    Output("bp-country", "options"),
    Output("bp-country", "value"),
    Output("bp-deposit-type", "options"),
    Output("bp-deposit-type", "value"),
    Output("bp-min-median", "value"),
    Output("bp-min-median", "disabled"),
    Output("bp-min-median-tooltip", "children"),
    Output("bp-min-median-tooltip", "style"),
    Output("bp-papers-results", "children"),
    Output("bp-deposits-results", "children"),
    Output("bp-samples-results", "children"),
    Output("bp-summary-results", "children"),
    Output("bp-selected-paper", "data", allow_duplicate=True),
    Output("bp-selected-deposit", "data", allow_duplicate=True),
    Input("bp-commodity", "value"),
    Input("bp-country", "value"),
    Input("bp-deposit-type", "value"),
    Input("bp-min-median", "value"),
    State("bp-min-median", "disabled"),
    prevent_initial_call=True,
)
def bp_update_papers(commodity, country, deposit_type, min_median, min_median_disabled):
    # a new commodity starts unfiltered and rebuilds the country list
    trigger = dash.ctx.triggered_id
    new_commodity = trigger == "bp-commodity"
    if new_commodity:
        country = deposit_type = None
    country_value = type_value = None if new_commodity else dash.no_update
    # the deposit type list depends on the commodity and country
    rebuild_types = trigger in ("bp-commodity", "bp-country")
    empty = (html.Div(), html.Div(), html.Div(), None, None)

    # a new commodity resets the minimum median to its default from the CSV
    min_median_outputs = (dash.no_update,) * 4
    if new_commodity:
        min_median = api.default_min_median(commodity)
        min_median_disabled = min_median is None
        min_median_outputs = (
            min_median,
            min_median_disabled,
            min_median_help(commodity, min_median),
            # no tooltip while the box is usable
            {} if min_median_disabled else HIDDEN,
        )

    if not commodity:
        return [], country_value, [], type_value, *min_median_outputs, html.Div(), *empty

    def failed(exc):
        logger.exception("Could not load GeoChem papers for %s", commodity)
        options = [] if new_commodity else dash.no_update
        return (
            options, country_value, options, type_value, *min_median_outputs,
            error_alert(exc), *empty,
        )

    try:
        # the type list is built from the papers before the type filter
        papers = api.get_papers(commodity, country, None if rebuild_types else deposit_type)
    except api.GeochemAPIError as exc:
        return failed(exc)

    # the country list depends only on the commodity, so it is built from the
    # unfiltered papers; failing it must not hide the papers
    children = []
    country_options = dash.no_update
    if new_commodity:
        try:
            country_options = api.get_countries(papers)
        except api.GeochemAPIError as exc:
            logger.exception("Could not load GeoChem countries for %s", commodity)
            country_options = []
            children.append(
                dbc.Alert([html.Strong("Country filter unavailable. "), str(exc)], color="warning")
            )

    type_options = dash.no_update
    if rebuild_types:
        try:
            type_options = api.get_deposit_types(papers, country)
        except api.GeochemAPIError as exc:
            logger.exception("Could not load GeoChem deposit types for %s", commodity)
            type_options = []
            children.append(
                dbc.Alert(
                    [html.Strong("Deposit type filter unavailable. "), str(exc)],
                    color="warning",
                )
            )
        # a type the new country doesn't have is cleared, not left to match nothing
        if deposit_type and deposit_type not in {o["value"] for o in type_options}:
            deposit_type = type_value = None
        if deposit_type:
            try:
                papers = api.get_papers(commodity, country, deposit_type)
            except api.GeochemAPIError as exc:
                return failed(exc)

    # an empty box means no minimum
    if not min_median_disabled and min_median is not None:
        try:
            papers = api.filter_by_median(papers, min_median)
        except api.GeochemAPIError as exc:
            return failed(exc)

    children.append(
        build_papers_grid(papers, is_group(commodity)) if papers else no_results_alert()
    )
    return (
        country_options, country_value, type_options, type_value, *min_median_outputs,
        html.Div(children), *empty,
    )


@callback(
    Output("bp-deposits-results", "children", allow_duplicate=True),
    Output("bp-samples-results", "children", allow_duplicate=True),
    Output("bp-summary-results", "children", allow_duplicate=True),
    Output("bp-selected-deposit", "data", allow_duplicate=True),
    Input("bp-selected-paper", "data"),
    State("bp-commodity", "value"),
    prevent_initial_call=True,
)
def bp_update_deposits(paper, commodity):
    if not paper or not commodity:
        return html.Div(), html.Div(), html.Div(), None

    paper_id = paper["paper_id"]
    try:
        # only the sites that matched the country / deposit type filters
        deposits = api.get_deposits(paper_id, paper["elements"], paper.get("site_ids"))
    except api.GeochemAPIError as exc:
        logger.exception("Could not load GeoChem deposits for %s", paper_id)
        return error_alert(exc), html.Div(), html.Div(), None

    deposits_grid = (
        build_deposits_grid(deposits, is_group(commodity), paper.get("site_medians"))
        if deposits
        else no_results_alert()
    )

    # no deposit is selected yet, so the summary is cleared
    return deposits_grid, html.Div(), html.Div(), None


@callback(
    Output("bp-selected-paper", "data"),
    Input("bp-papers-grid", "selectedRows"),
    prevent_initial_call=True,
)
def bp_select_paper(selected_rows):
    return selected_rows[0] if selected_rows else None


@callback(
    Output("bp-selected-deposit", "data"),
    Input("bp-deposits-grid", "selectedRows"),
    prevent_initial_call=True,
)
def bp_select_deposit(selected_rows):
    return selected_rows[0] if selected_rows else None


@callback(
    Output("bp-samples-results", "children", allow_duplicate=True),
    Output("bp-summary-results", "children", allow_duplicate=True),
    Input("bp-selected-deposit", "data"),
    Input("bp-include-bdl", "value"),
    State("bp-commodity", "value"),
    prevent_initial_call=True,
)
def bp_update_samples(deposit, include_bdl, commodity):
    if not deposit or not commodity:
        return html.Div(), html.Div()

    paper_id = deposit["paper_id"]
    site_id = deposit["site_id"]
    deposit_name = deposit.get("deposit_name")
    try:
        samples = api.get_samples(paper_id, site_id, tuple(deposit["elements"]))
    except api.GeochemAPIError as exc:
        logger.exception("Could not load GeoChem samples for %s", site_id)
        return error_alert(exc), html.Div()

    # off: detected (positive) grades only
    if not include_bdl:
        samples = api.detected_only(samples)

    grouped = is_group(commodity)
    samples_grid = build_samples_grid(samples, grouped) if samples else no_results_alert()
    if grouped:
        return samples_grid, build_group_summary(samples, commodity, deposit_name)
    detected_units = {s.get("grade_unit") for s in api.detected_only(samples)}
    summary = build_grade_summary(
        api.summarize_grades(samples, commodity),
        deposit_name,
        mixed_units=detected_units if len(detected_units) > 1 else None,
    )

    return samples_grid, summary
