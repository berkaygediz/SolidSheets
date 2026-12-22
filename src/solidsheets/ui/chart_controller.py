"""Chart execution and saving helpers for MainWindow."""

from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QMessageBox

from solidsheets.charts import (
    ChartKind,
    ChartResult,
    build_chart,
    export_chart_png,
    export_chart_svg,
    extract_chart_data,
)


def execute_chart_command(win, command: str) -> None:
    """Extract aligned data from selection, build a chart, and add it to GraphDock."""
    aliases = {
        "similargraph": "line",
        "pointgraph": "point",
        "bargraph": "bar",
        "piegraph": "pie",
        "linearregression": "regression",
    }
    kind: ChartKind = aliases.get(command.lower(), command.lower())  # type: ignore[assignment]
    rect = win.grid.selected_rect()
    if rect is None:
        QMessageBox.warning(win, win.t("chart_error_title"), win.t("chart_regression_need_pairs"))
        return

    s = win.app_settings if hasattr(win, "app_settings") else None
    dec_mode = s.decimal_separator if s is not None else "auto"
    chart_h = s.chart_height if s is not None else 260
    line_w = s.chart_line_width if s is not None else 2
    show_pts = s.chart_show_points if s is not None else False
    auto_rng = s.chart_auto_range if s is not None else True
    extracted = extract_chart_data(win.document.active_sheet, rect, decimal_mode=dec_mode)

    try:
        if not extracted.series:
            raise ValueError(win.t("chart_no_numeric"))

        if kind in ("bar", "pie") and extracted.aggregated:
            agg_labels = [item[0] for item in extracted.aggregated]
            agg_vals = [item[1] for item in extracted.aggregated]
            result = build_chart(
                kind,
                agg_vals,
                x_label=extracted.x_label,
                y_label=extracted.y_label,
                labels=agg_labels,
                series_name=extracted.series[0][0],
                sort_order=win.graph_dock.current_sort_order(),
                theme=win._tokens,
                title_override=win.t(f"chart_{kind}"),
                line_width=line_w,
                show_points=show_pts,
                auto_range=auto_rng,
            )
        else:
            if kind == "regression" and (not extracted.pairs or len(extracted.pairs) < 2):
                raise ValueError(win.t("chart_regression_need_pairs"))
            result = build_chart(
                kind,
                extracted.series[0][1],
                x_label=extracted.x_label,
                y_label=extracted.y_label,
                pairs=extracted.pairs,
                labels=extracted.labels,
                series_name=extracted.series[0][0],
                series_list=extracted.series,
                sort_order=win.graph_dock.current_sort_order(),
                theme=win._tokens,
                title_override=win.t(f"chart_{kind}"),
                line_width=line_w,
                show_points=show_pts,
                auto_range=auto_rng,
            )
    except ValueError as exc:
        QMessageBox.warning(win, win.t("chart_error_title"), str(exc))
        return

    win.graph_dock.add_chart(
        result,
        on_save_png=lambda res: save_chart_dialog(win, res, "png"),
        on_save_svg=lambda res: save_chart_dialog(win, res, "svg"),
        chart_height=chart_h,
    )
    win.graph_dock.open_drawer(animate=True)
    win.show_status(result.summary, 5000)


def save_chart_dialog(win, result: ChartResult, ext: str) -> None:
    """Prompt and export a chart card to PNG or SVG."""
    filt = "PNG (*.png)" if ext == "png" else "SVG (*.svg)"
    path, _ = QFileDialog.getSaveFileName(win, win.t("save"), f"{result.kind}.{ext}", filt)
    if not path:
        return
    try:
        export_chart_png(result, path) if ext == "png" else export_chart_svg(result, path)
    except Exception:  # noqa: BLE001
        QMessageBox.warning(win, win.t("error"), win.t("io_failed"))
