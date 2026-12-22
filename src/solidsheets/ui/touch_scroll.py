"""Shared touch kinetic scroll helper matching desktop layout (zero rubber-band overshoot)."""

from __future__ import annotations

from PySide6.QtWidgets import QAbstractScrollArea, QScroller, QScrollerProperties


def install_touch_scroll(
    area: QAbstractScrollArea,
    *,
    horizontal: bool = False,
    vertical: bool = True,
) -> QScroller:
    """Attach smooth kinetic touch scrolling with OvershootAlwaysOff (no rubber-band stretch)."""
    viewport = area.viewport()
    QScroller.grabGesture(viewport, QScroller.ScrollerGestureType.TouchGesture)
    scroller = QScroller.scroller(viewport)
    props = scroller.scrollerProperties()
    off = QScrollerProperties.OvershootPolicy.OvershootAlwaysOff
    props.setScrollMetric(QScrollerProperties.ScrollMetric.HorizontalOvershootPolicy, off)
    props.setScrollMetric(QScrollerProperties.ScrollMetric.VerticalOvershootPolicy, off)
    props.setScrollMetric(QScrollerProperties.ScrollMetric.OvershootDragDistanceFactor, 0.0)
    props.setScrollMetric(QScrollerProperties.ScrollMetric.OvershootScrollDistanceFactor, 0.0)
    props.setScrollMetric(QScrollerProperties.ScrollMetric.DecelerationFactor, 0.30)
    props.setScrollMetric(QScrollerProperties.ScrollMetric.DragStartDistance, 0.004)
    if horizontal and not vertical:
        props.setScrollMetric(QScrollerProperties.ScrollMetric.AxisLockThreshold, 0.6)
    elif vertical and not horizontal:
        props.setScrollMetric(QScrollerProperties.ScrollMetric.AxisLockThreshold, 0.6)
    scroller.setScrollerProperties(props)
    return scroller


def uninstall_touch_scroll(area: QAbstractScrollArea) -> None:
    """Detach touch kinetic scroller cleanly from `area`."""
    QScroller.ungrabGesture(area.viewport())
