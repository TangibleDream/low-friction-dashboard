import re
import time
import html
import calendar
from pathlib import Path
from flask import Flask, render_template_string, Response, request, jsonify
from utils.board_etl import (
    complete_task as etl_complete_task, 
    delete_line,
    get_monthly_social_stats,
    make_line_today,
    move_line_to_bottom,
    normalize_task_lines,
    parse_date,
    parse_tasks,
    shift_task_with_fib_capacity, 
    toggle_line_focus,
    uncomplete_task as etl_uncomplete_task,
    update_step_goal_from_weight 
) 
import uuid
from datetime import datetime, timedelta

app = Flask(__name__)
TASK_FILE = Path("tasks.txt")

# Templates

HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="en" data-bs-theme="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ADHD Executive Focus Engine</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
    <style>
        body { font-family: system-ui, -apple-system, sans-serif; background-color: #0f172a; }
        .card { background-color: #1e293b; border-color: #334155; }
        .badge-strong { background-color: #ef4444; }
        .badge-fluid { background-color: #06b6d4; }
        .badge-arbitrary { background-color: #f59e0b; color: #000; }
        .btn-complete { padding: 0.1rem 0.4rem; font-size: 0.75rem; border-radius: 0.25rem; }

        .table-fixed {
            table-layout: fixed;
            width: 100%;
        }

        .table-fixed th, .table-fixed td {
            vertical-align: top;
        }

        .task-title-cell {
            word-break: break-word;
            overflow-wrap: anywhere;
        }

        .time-badge {
            transition: all 0.3s ease;
            font-weight: 600;
        }
        .time-badge.time-passed {
            color: #6c757d !important;
            opacity: 0.6;
        }
        .time-badge.time-distant {
            color: #0dcaf0 !important;
        }
        .time-badge.time-upcoming {
            color: #fd7e14 !important;
        }
        .time-badge.time-imminent {
            color: #dc3545 !important;
            font-weight: 700 !important;
            animation: pulse-urgent 1.5s infinite;
        }

        @keyframes pulse-urgent {
            0% { opacity: 1; }
            50% { opacity: 0.4; }
            100% { opacity: 1; }
        }

        .subtask-text-container {
            min-width: 0;
            flex-grow: 1;
            word-break: break-word;
            overflow-wrap: anywhere;
        }

        .subtask-action-container {
            display: inline-flex;
            align-items: center;
            justify-content: flex-end;
            min-width: 75px;
        }

        .weigh-in-group {
            display: none;
        }

        /* Show when the row is marked focused/selected */
        .task-row.is-selected .weigh-in-group,
        .task-row:focus-within .weigh-in-group,
        .task-row[data-focused="true"] .weigh-in-group {
            display: flex;
        }

        .btn-complete-subtask {
            font-weight: 600;
            line-height: 1.4;
            transition: all 0.15s ease-in-out;
        }

        .action-cell {
            width: 320px !important;
            white-space: nowrap;
        }

        @media (max-width: 991px) {
            .table-fixed {
                table-layout: auto !important;
            }

            th, td {
                white-space: normal !important;
            }

            .action-cell {
                width: auto !important;
            }

            .mobile-action-grid {
                display: grid !important;
                grid-template-columns: repeat(3, 1fr) !important;
                gap: 0.25rem !important;
                width: 100% !important;
            }

            .mobile-action-grid .btn {
                padding: 0.3rem 0.2rem !important;
                font-size: 0.75rem !important;
                display: flex;
                align-items: center;
                justify-content: center;
            }
        }

        @media (max-width: 575px) {
            .table-responsive table, 
            .table-responsive thead, 
            .table-responsive tbody, 
            .table-responsive th, 
            .table-responsive td, 
            .table-responsive tr { 
                display: block !important; 
            }

            .table-responsive thead {
                display: none !important;
            }

            .table-responsive tr.task-row {
                margin-bottom: 0.75rem;
                border: 1px solid #334155 !important;
                border-radius: 0.5rem;
                padding: 0.75rem;
                background-color: #1e293b;
            }

            .table-responsive td {
                padding: 0.25rem 0 !important;
                border: none !important;
            }

            .mobile-meta-row {
                display: flex;
                align-items: center;
                gap: 0.5rem;
                margin-bottom: 0.5rem;
            }

            .mobile-action-grid {
                grid-template-columns: repeat(3, 1fr) !important;
                margin-top: 0.5rem;
            }
        }

        /* Tile View Grid */
        .today-tile-grid {
            display: grid;
            gap: 0.75rem;
            padding: 0.75rem;
        }

        .today-tile {
            background-color: #162032;
            border: 1px solid #334155;
            border-radius: 0.5rem;
            padding: 0.75rem;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            cursor: pointer;
            transition: border-color 0.15s ease, background-color 0.15s ease;
            min-height: 150px;
        }

        .today-tile:hover {
            border-color: #475569;
        }

        .today-tile.is-focused {
            background-color: rgba(13, 202, 240, 0.12);
            border: 2px solid #0dcaf0;
        }

        .today-tile .weigh-in-group {
            display: none;
        }

        .today-tile.is-selected .weigh-in-group,
        .today-tile:focus-within .weigh-in-group,
        .today-tile[data-focused="true"] .weigh-in-group {
            display: flex;
        }

        @media (max-width: 575px) {
            .today-tile-grid {
                grid-template-columns: 1fr !important;
            }
        }

    </style>
</head>
<body class="text-light py-4">
    <div class="container">
        <header class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-4 pb-2 border-bottom border-secondary">
            <h1 class="h3 m-0 text-cyan">⚡ Executive Focus Engine</h1>

            <form id="tag-filter-form" class="position-relative flex-grow-1 mx-md-3" style="max-width: 420px;" autocomplete="off">
                <div class="input-group input-group-sm">
                    <span class="input-group-text bg-dark border-secondary text-info">#</span>
                    <input type="text"
                           id="tag-filter-input"
                           class="form-control bg-dark text-light border-secondary"
                           placeholder="Filter agenda by tag(s)..."
                           aria-label="Filter agenda by tags">
                    <button type="submit"
                            id="btn-tag-filter-submit"
                            class="btn btn-outline-info"
                            title="Show filtered chronological agenda">🔍</button>
                </div>
                <div id="tag-filter-dropdown"
                     class="list-group position-absolute w-100 shadow-lg border border-info mt-1"
                     style="display: none; z-index: 1055; max-height: 220px; overflow-y: auto; background-color: #0f172a;">
                </div>
            </form>
            <button type="button"
                    id="btn-stormcloud"
                    class="btn btn-sm btn-outline-secondary ms-2"
                    title="Bad weather: shift today's #sunny-day tasks to next available Fib day">
                ⛈️
            </button>

            <div class="d-flex align-items-center gap-3">
                <span class="badge bg-outline-light border text-muted" id="status-badge">Live Sync Active</span>
                <button class="btn btn-outline-info btn-sm me-2 fw-semibold" data-bs-toggle="modal" data-bs-target="#statsModal" id="btnOpenStats">
                    📊 Stats
                </button>
            </div>
        </header>

        <div id="shift-ribbon-container" class="mb-3" style="display: none;">
            <div id="shift-ribbon" class="alert alert-info d-flex justify-content-between align-items-center py-2 px-3 mb-0 shadow-sm border-info" role="alert">
                <div class="d-flex align-items-center gap-2">
                    <span>📅</span>
                    <strong id="shift-ribbon-text"></strong>
                </div>
                <button type="button" class="btn-close btn-sm" aria-label="Close" onclick="hideShiftRibbon()"></button>
            </div>
        </div>

        <div id="dashboard-content">
            {% include 'board_partial.html' %}
        </div>
    </div>

    <script>
        let evtSource;
        let resynchRowLimit = Math.max(1, parseInt(localStorage.getItem('resynch_row_limit') || '2', 10) || 2);

        function applyResynchRowLimit() {
            document.querySelectorAll('.resynch-stats-widget').forEach(widget => {
                const input = widget.querySelector('.resynch-rows-input');
                if (input && document.activeElement !== input) {
                    input.value = resynchRowLimit;
                }
                widget.querySelectorAll('.resynch-weight-row').forEach((row, idx) => {
                    row.classList.toggle('d-none', idx >= resynchRowLimit);
                });
            });
        }

        function handleResynchRowInput(e) {
            if (e.target && e.target.classList.contains('resynch-rows-input')) {
                const val = Math.max(1, parseInt(e.target.value, 10) || 2);
                resynchRowLimit = val;
                localStorage.setItem('resynch_row_limit', String(val));
                applyResynchRowLimit();
            }
        }

        document.addEventListener('input', handleResynchRowInput);
        document.addEventListener('change', handleResynchRowInput);

        document.addEventListener('change', (e) => {
            if (e.target && e.target.classList.contains('resynch-rows-input')) {
                let val = parseInt(e.target.value, 10) || 2;
                if (val < 1) val = 1;
                resynchRowLimit = val;
                e.target.value = val;
                localStorage.setItem('resynch_row_limit', String(val));
                applyResynchRowLimit();
            }
        });

        function disposeTooltips() {
            const tooltips = document.querySelectorAll('.tooltip');
            tooltips.forEach(t => t.remove());
            const elements = document.querySelectorAll('[data-bs-toggle="tooltip"]');
            elements.forEach(el => {
                const instance = bootstrap.Tooltip.getInstance(el);
                if (instance) instance.dispose();
            });
        }

        // Track when a modal is closing due to an intentional save
        const modalSavingState = {
            addTaskModal: false,
            editTaskModal: false,
        };

        function isModalFormDirty(modalId) {
            const modal = document.getElementById(modalId);
            if (!modal) return false;

            const inputs = modal.querySelectorAll('input[type="text"], input[type="date"], input[type="time"], textarea');
            return Array.from(inputs).some(el => {
                const current = (el.value || '').trim();
                // Compare against initial value recorded when modal opened
                const initial = el.dataset.initialValue !== undefined ? el.dataset.initialValue : '';
                return current !== initial;
            });
        }

        function snapshotModalInitialValues(modalId) {
            const modal = document.getElementById(modalId);
            if (!modal) return;
            modal.querySelectorAll('input[type="text"], input[type="date"], input[type="time"], textarea').forEach(el => {
                el.dataset.initialValue = (el.value || '').trim();
            });
        }

        document.addEventListener('DOMContentLoaded', () => {
            ['addTaskModal', 'editTaskModal'].forEach(modalId => {
                const modalEl = document.getElementById(modalId);
                if (!modalEl) return;

                modalEl.addEventListener('shown.bs.modal', () => {
                    modalSavingState[modalId] = false;
                    snapshotModalInitialValues(modalId);
                });

                modalEl.addEventListener('hide.bs.modal', (e) => {
                    if (modalSavingState[modalId]) return;
                    if (isModalFormDirty(modalId)) {
                        const discard = window.confirm("You have unsaved changes. Discard them and close?");
                        if (!discard) {
                            e.preventDefault();
                        }
                    }
                });
            });
        });

        function playImminentAlertSound() {
            try {
                const AudioContext = window.AudioContext || window.webkitAudioContext;
                if (!AudioContext) return;
                const ctx = new AudioContext();
                
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                
                osc.type = 'sine';
                osc.frequency.setValueAtTime(880, ctx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.15);
                
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.15);
                
                osc.connect(gain);
                gain.connect(ctx.destination);
                
                osc.start();
                osc.stop(ctx.currentTime + 0.15);
            } catch (e) {
                console.log('Audio alert blocked or unsupported');
            }
        }

        let activeTagFilterTerms = [];

        let todayViewMode = localStorage.getItem('today_view_mode') || 'list';
        let todayTileLimit = Math.max(1, parseInt(localStorage.getItem('today_tile_limit') || '10', 10) || 10);

        function computeTileGridCols(count) {
            // Square to slightly landscape: cols = ceil(sqrt(n))
            // 1->1x1, 2->2x1, 4->2x2, 5->3x2, 6->3x2, 9->3x3, 10->4x3
            if (count <= 0) return 1;
            return Math.ceil(Math.sqrt(count));
        }

        function renderTodayView() {
            const listView = document.getElementById('today-list-view');
            const tileView = document.getElementById('today-tile-view');
            const tileGrid = document.getElementById('today-tile-grid');
            const btnList = document.getElementById('btn-view-list');
            const btnTile = document.getElementById('btn-view-tile');
            const limitGroup = document.getElementById('tile-limit-group');
            const limitInput = document.getElementById('tile-limit-input');

            if (!listView || !tileView || !tileGrid) return;

            if (btnList && btnTile) {
                btnList.classList.toggle('active', todayViewMode === 'list');
                btnTile.classList.toggle('active', todayViewMode === 'tile');
            }
            if (limitGroup) {
                limitGroup.style.display = todayViewMode === 'tile' ? 'flex' : 'none';
            }
            if (limitInput) {
                limitInput.value = todayTileLimit;
            }

            if (todayViewMode === 'list') {
                listView.style.display = '';
                tileView.style.display = 'none';
                return;
            }

            // Build tiles from all rendered Today task rows (including collapsed ones)
            const rows = Array.from(document.querySelectorAll('#today-list-view tr.task-row'));
            const visibleRows = rows.slice(0, todayTileLimit);
            const cols = computeTileGridCols(visibleRows.length);

            tileGrid.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;

            if (visibleRows.length === 0) {
                tileGrid.innerHTML = `<div class="text-center text-muted py-3 fst-italic" style="grid-column: 1 / -1;">No active tasks scheduled for today!</div>`;
            } else {
                tileGrid.innerHTML = visibleRows.map(row => {
                    const isFocused = row.getAttribute('data-focused') === 'true';
                    const raw = (row.getAttribute('data-raw') || '').replace(/"/g, '&quot;');
                    const tags = row.getAttribute('data-tags') || '';
                    const dayKey = row.getAttribute('data-day-key') || '';
                    const displayTime = row.getAttribute('data-display-time') || '';
                    const fib = row.getAttribute('data-fib') || '0';

                    const cells = row.querySelectorAll('td');
                    const typeHtml = cells[0]?.innerHTML || '';
                    const timeHtml = cells[1]?.textContent?.trim() || displayTime;
                    const ctxHtml = cells[2]?.innerHTML || '';
                    const descHtml = cells[3]?.innerHTML || '';
                    const tagsHtml = cells[4]?.innerHTML || '';
                    const actionHtml = cells[5]?.innerHTML || '';

                    return `
                        <div class="today-tile task-row ${isFocused ? 'is-focused' : ''}"
                             data-raw="${raw}"
                             data-tags="${tags}"
                             data-day-key="${dayKey}"
                             data-display-time="${displayTime.replace(/"/g, '&quot;')}"
                             data-fib="${fib}"
                             data-focused="${isFocused ? 'true' : 'false'}">
                            <div>
                                <div class="d-flex justify-content-between align-items-center gap-2 mb-2 flex-wrap">
                                    <div class="d-flex align-items-center gap-1 flex-wrap">${typeHtml} ${ctxHtml}</div>
                                    <span class="time-badge text-info small fw-semibold" data-time-str="${timeHtml}">${timeHtml}</span>
                                </div>
                                <div class="mb-2">${descHtml}</div>
                                <div class="d-flex flex-wrap gap-1 mb-2">${tagsHtml}</div>
                            </div>
                            <div class="d-flex justify-content-end pt-2 border-top border-secondary-subtle">
                                ${actionHtml}
                            </div>
                        </div>
                    `;
                }).join('');
            }

            listView.style.display = 'none';
            tileView.style.display = 'block';
            initTooltips();
            updateTimeBadgeProximity();
        }

        function getActiveTagHistory() {
            const jsonEl = document.getElementById('active-tags-json');
            if (!jsonEl) return [];
            try {
                return JSON.parse(jsonEl.textContent || '[]');
            } catch (e) {
                return [];
            }
        }

        document.getElementById('btn-stormcloud')?.addEventListener('click', async () => {
            const confirmed = window.confirm("Does today have bad weather?\n\nClick OK to shift today's #sunny-day tasks to the next day with available Fibonacci capacity.");
            if (!confirmed) return;

            const btn = document.getElementById('btn-stormcloud');
            btn.disabled = true;
            try {
                const res = await fetch('/bad_weather_shift', { method: 'POST' });
                const payload = await res.json();
                if (payload.count > 0) {
                    const summary = payload.moved.map(m => `• ${m.title} → ${m.target_date}`).join('\n');
                    alert(`${payload.message}\n\n${summary}`);
                } else {
                    alert(payload.message || "No #sunny-day tasks to shift.");
                }
                window.location.reload();
            } catch (err) {
                alert("Failed to shift #sunny-day tasks.");
            } finally {
                btn.disabled = false;
            }
        });

        function renderTagDropdown(filterQuery = '') {
            const dropdown = document.getElementById('tag-filter-dropdown');
            const input = document.getElementById('tag-filter-input');
            if (!dropdown || !input) return;

            const allTags = getActiveTagHistory();
            // Support typing multiple space/comma-separated tags; narrow on the last token
            const tokens = filterQuery.split(/[\s,]+/);
            const currentToken = (tokens[tokens.length - 1] || '').replace(/^#/, '').toLowerCase();
            const alreadyChosen = new Set(
                tokens.slice(0, -1).map(t => t.replace(/^#/, '').toLowerCase()).filter(Boolean)
            );

            // Collect tag sets from all rendered current + future tasks so stacked dropdown options only show valid intersections
            const taskTagSets = [];
            const seenDropdownRaw = new Set();
            document.querySelectorAll('#default-board-sections [data-tags]').forEach(el => {
                const raw = el.getAttribute('data-raw') || '';
                if (!raw || seenDropdownRaw.has(raw)) return;
                seenDropdownRaw.add(raw);
                taskTagSets.push(
                    new Set((el.getAttribute('data-tags') || '').toLowerCase().split(/\s+/).filter(Boolean))
                );
            });

            const matches = allTags.filter(tag => {
                const low = tag.toLowerCase();
                if (alreadyChosen.has(low)) return false;
                if (currentToken && !low.includes(currentToken)) return false;
                if (alreadyChosen.size === 0) return true;
                return taskTagSets.some(tagSet =>
                    tagSet.has(low) && Array.from(alreadyChosen).every(chosen => tagSet.has(chosen))
                );
            });

            if (matches.length === 0) {
                dropdown.style.display = 'none';
                dropdown.innerHTML = '';
                return;
            }

            dropdown.innerHTML = matches.map(tag => `
                <button type="button"
                        class="list-group-item list-group-item-action bg-dark text-light border-secondary py-1 px-2 small tag-dropdown-option d-flex justify-content-between align-items-center"
                        data-tag="${tag}">
                    <span><span class="text-info">#</span>${tag}</span>
                    <span class="text-muted" style="font-size: 0.7rem;">Select</span>
                </button>
            `).join('');
            dropdown.style.display = 'block';
        }

        function hideTagDropdown() {
            const dropdown = document.getElementById('tag-filter-dropdown');
            if (dropdown) dropdown.style.display = 'none';
        }

        function parseFilterTags(rawInput) {
            return Array.from(new Set(
                (rawInput || '')
                    .split(/[\s,]+/)
                    .map(t => t.trim().replace(/^#/, '').toLowerCase())
                    .filter(Boolean)
            ));
        }

        function applyTagAgendaFilter(tagsList) {
            const agendaContainer = document.getElementById('filtered-agenda-container');
            const agendaList = document.getElementById('filtered-agenda-list');
            const agendaLabel = document.getElementById('filtered-agenda-tags-label');
            const agendaCount = document.getElementById('filtered-agenda-count');
            const defaultSections = document.getElementById('default-board-sections');

            if (!agendaContainer || !agendaList || !defaultSections) return;

            activeTagFilterTerms = tagsList;
            if (!tagsList || tagsList.length === 0) {
                agendaContainer.style.display = 'none';
                defaultSections.style.display = '';
                return;
            }

            // Collect tasks in chronological order: Today first, then Future
            const seenRaw = new Set();
            const candidates = [];

            document.querySelectorAll('#default-board-sections tr.task-row[data-tags]').forEach(row => {
                const raw = row.getAttribute('data-raw') || '';
                if (!raw || seenRaw.has(raw)) return;
                seenRaw.add(raw);
                const titleHtml = row.querySelector('.task-title-cell')?.innerHTML || '';
                const editBtn = row.querySelector('.btn-edit-task');
                candidates.push({
                    raw,
                    tags: (row.getAttribute('data-tags') || '').toLowerCase().split(/\s+/).filter(Boolean),
                    dayKey: row.getAttribute('data-day-key') || '',
                    displayTime: row.getAttribute('data-display-time') || '',
                    fib: parseFloat(row.getAttribute('data-fib') || '0') || 0,
                    titleHtml,
                    editBtnHtml: editBtn ? editBtn.outerHTML : '',
                    isToday: true
                });
            });

            document.querySelectorAll('#default-board-sections li.list-group-item[data-tags]').forEach(item => {
                const raw = item.getAttribute('data-raw') || '';
                if (!raw || seenRaw.has(raw)) return;
                seenRaw.add(raw);
                const titleSpan = item.querySelector('.future-task-title');
                const editBtn = item.querySelector('.btn-edit-task');
                candidates.push({
                    raw,
                    tags: (item.getAttribute('data-tags') || '').toLowerCase().split(/\s+/).filter(Boolean),
                    dayKey: item.getAttribute('data-day-key') || '',
                    displayTime: item.getAttribute('data-display-time') || '',
                    fib: parseFloat(item.getAttribute('data-fib') || '0') || 0,
                    titleHtml: titleSpan ? titleSpan.innerHTML : '',
                    editBtnHtml: editBtn ? editBtn.outerHTML : '',
                    isToday: false
                });
            });

            // Match tasks containing ALL of the selected tags (AND logic by default)
            const matched = candidates.filter(c =>
                tagsList.every(filterTag => c.tags.includes(filterTag))
            );

            // Compute Day Total Fib per dayKey across matched tasks
            const dayFibTotals = {};
            matched.forEach(m => {
                if (m.dayKey) {
                    dayFibTotals[m.dayKey] = (dayFibTotals[m.dayKey] || 0) + m.fib;
                }
            });

            let lastDayKey = null;
            agendaList.innerHTML = matched.length === 0
                ? `<li class="list-group-item bg-transparent text-muted fst-italic border-secondary">No current or future tasks match all of ${tagsList.map(t => '#' + t).join(' + ')}.</li>`
                : matched.map(m => {
                    const isFirstOfDay = m.dayKey !== lastDayKey;
                    lastDayKey = m.dayKey;
                    const dayFib = dayFibTotals[m.dayKey] || 0;
                    const formattedFib = Number.isInteger(dayFib) ? dayFib : dayFib.toFixed(1);

                    const liClass = isFirstOfDay
                        ? 'list-group-item border-start border-4 border-info text-light border-secondary d-flex justify-content-between align-items-center gap-3'
                        : 'list-group-item bg-transparent text-light border-secondary d-flex justify-content-between align-items-center gap-3';
                    const liStyle = isFirstOfDay ? 'style="background-color: rgba(13, 202, 240, 0.08);"' : '';
                    const timeBadgeClass = isFirstOfDay ? 'badge bg-info text-dark me-2' : 'badge bg-secondary me-2';
                    const dayTotalBadge = isFirstOfDay
                        ? `<span class="badge text-light border border-info-subtle me-2" style="background-color: #6b21a8;" title="Total Fibonacci scheduled for this day">⚡ Day Total: ${formattedFib}</span>`
                        : '';
                    const titleClass = isFirstOfDay ? 'fw-semibold text-info' : 'fw-semibold';
                    const tagBadges = m.tags
                        .filter(t => t !== 'focus' && t !== 'preserve_subtasks' && !t.startsWith('fib:'))
                        .map(t => `<span class="badge bg-dark border ${tagsList.includes(t) ? 'border-info text-info' : 'border-secondary text-light'} ms-1 tag-filter-pill" data-tag="${t}" style="cursor: pointer;" title="Filter agenda by #${t}">#${t}</span>`)
                        .join('');

                    const actionBtn = m.isToday
                        ? `<button data-raw="${m.raw.replace(/"/g, '&quot;')}" class="btn btn-outline-success btn-complete-task">✓ Done</button>`
                        : `<button data-raw="${m.raw.replace(/"/g, '&quot;')}" class="btn btn-outline-info btn-make-today">📌 Today</button>`;

                    return `
                        <li class="${liClass}" ${liStyle}>
                            <div class="text-truncate flex-grow-1 min-w-0">
                                <span class="${timeBadgeClass}">${m.displayTime}</span>
                                ${dayTotalBadge}
                                <span class="${titleClass}">${m.titleHtml}</span>
                                ${tagBadges}
                            </div>
                            <div class="btn-group btn-group-sm flex-shrink-0">
                                ${m.editBtnHtml}
                                ${actionBtn}
                            </div>
                        </li>
                    `;
                }).join('');

            agendaLabel.textContent = tagsList.map(t => `#${t}`).join(' ');
            agendaCount.textContent = `${matched.length} Task${matched.length === 1 ? '' : 's'}`;
            defaultSections.style.display = 'none';
            agendaContainer.style.display = 'block';
            initTooltips();
        }

        function resetTagAgendaFilter() {
            const input = document.getElementById('tag-filter-input');
            const agendaContainer = document.getElementById('filtered-agenda-container');
            const defaultSections = document.getElementById('default-board-sections');

            activeTagFilterTerms = [];
            if (input) input.value = '';
            hideTagDropdown();
            if (agendaContainer) agendaContainer.style.display = 'none';
            if (defaultSections) defaultSections.style.display = '';
        }

        document.addEventListener('DOMContentLoaded', () => {
            const filterForm = document.getElementById('tag-filter-form');
            const filterInput = document.getElementById('tag-filter-input');

            if (filterInput) {
                filterInput.addEventListener('focus', () => {
                    renderTagDropdown(filterInput.value);
                });

                filterInput.addEventListener('input', () => {
                    renderTagDropdown(filterInput.value);
                });
            }

            if (filterForm) {
                filterForm.addEventListener('submit', (e) => {
                    e.preventDefault();
                    hideTagDropdown();
                    const tags = parseFilterTags(filterInput ? filterInput.value : '');
                    applyTagAgendaFilter(tags);
                });
            }
            document.addEventListener('click', (e) => {
                if (e.target.closest('#btn-view-list')) {
                    todayViewMode = 'list';
                    localStorage.setItem('today_view_mode', 'list');
                    renderTodayView();
                } else if (e.target.closest('#btn-view-tile')) {
                    todayViewMode = 'tile';
                    localStorage.setItem('today_view_mode', 'tile');
                    renderTodayView();
                }
            });

            document.addEventListener('change', (e) => {
                if (e.target && e.target.id === 'tile-limit-input') {
                    let val = parseInt(e.target.value, 10) || 10;
                    if (val < 1) val = 1;
                    todayTileLimit = val;
                    e.target.value = val;
                    localStorage.setItem('today_tile_limit', String(val));
                    renderTodayView();
                }
            });
        });

        document.addEventListener('click', (e) => {
            const row = e.target.closest('.task-row');
            // DELETE these lines from top-level:
            const clickedInsideFilter = e.target.closest('#tag-filter-form');
            const clickedInsideAgenda = e.target.closest('#filtered-agenda-container');
            const clickedInsideModal = e.target.closest('.modal');
            const clickedTagPill = e.target.closest('.tag-filter-pill');

            if (!clickedInsideFilter) {
                hideTagDropdown();
            }

            if (activeTagFilterTerms.length > 0 && !clickedInsideFilter && !clickedInsideAgenda && !clickedInsideModal && !clickedTagPill) {
                resetTagAgendaFilter();
            }
            if (!row) return;
            // Ignore clicks on action buttons or inside the input itself
            if (e.target.closest('button, a, .weigh-in-group, .tag-filter-pill')) return;

            const alreadySelected = row.classList.contains('is-selected');
            document.querySelectorAll('.task-row.is-selected').forEach(r => r.classList.remove('is-selected'));
            if (!alreadySelected) {
                row.classList.add('is-selected');
                const input = row.querySelector('.weigh-in-input');
                if (input) input.focus();
            }
        });

        // Selecting a tag from the dropdown appends it to the filter input (supporting multiple tags)
        document.addEventListener('click', (e) => {
            const optionBtn = e.target.closest('.tag-dropdown-option');
            if (optionBtn) {
                e.stopPropagation();
                const chosenTag = optionBtn.getAttribute('data-tag');
                const filterInput = document.getElementById('tag-filter-input');
                if (filterInput && chosenTag) {
                    const tokens = filterInput.value.split(/[\s,]+/).filter(Boolean);
                    // Replace partial trailing token if user was mid-typing, otherwise append
                    const lastToken = tokens[tokens.length - 1] || '';
                    if (lastToken && !getActiveTagHistory().some(t => t.toLowerCase() === lastToken.replace(/^#/, '').toLowerCase())) {
                        tokens[tokens.length - 1] = chosenTag;
                    } else if (!tokens.some(t => t.replace(/^#/, '').toLowerCase() === chosenTag.toLowerCase())) {
                        tokens.push(chosenTag);
                    }
                    filterInput.value = tokens.join(' ') + ' ';
                    filterInput.focus();
                    renderTagDropdown(filterInput.value);
                }
                return;
            }

            // Clicking outside the filter bar, filtered agenda, or open edit modal resets to default view
            const clickedInsideFilter = e.target.closest('#tag-filter-form');
            const clickedInsideAgenda = e.target.closest('#filtered-agenda-container');
            const clickedInsideModal = e.target.closest('.modal');

            if (!clickedInsideFilter) {
                hideTagDropdown();
            }

            if (activeTagFilterTerms.length > 0 && !clickedInsideFilter && !clickedInsideAgenda && !clickedInsideModal) {
                resetTagAgendaFilter();
            }
        });

        document.addEventListener('click', (e) => {
            const tagPill = e.target.closest('.tag-filter-pill');
            if (!tagPill) return;

            e.stopPropagation();
            const tag = (tagPill.getAttribute('data-tag') || '').replace(/^#/, '').trim().toLowerCase();
            if (!tag) return;

            const filterInput = document.getElementById('tag-filter-input');
            if (filterInput) {
                filterInput.value = tag;
            }
            hideTagDropdown();
            applyTagAgendaFilter([tag]);
        });

        const alertedTimes = new Set();

        function updateTimeBadgeProximity() {
            const now = new Date();
            const currentMinutes = now.getHours() * 60 + now.getMinutes();
            const timeElements = document.querySelectorAll('.time-badge, [data-time-str]');

            timeElements.forEach(el => {
                const timeStr = el.getAttribute('data-time-str') || el.textContent.trim();
                const match = timeStr.match(/(?:^|\s)(\d{1,2}):(\d{2})\s*(am|pm)?\b/i);
                if (!match) return;

                let hours = parseInt(match[1], 10);
                const minutes = parseInt(match[2], 10);
                const meridian = match[3] ? match[3].toLowerCase() : null;

                if (meridian === 'pm' && hours < 12) {
                    hours += 12;
                } else if (meridian === 'am' && hours === 12) {
                    hours = 0;
                }

                const taskMinutes = hours * 60 + minutes;
                const diffMinutes = taskMinutes - currentMinutes;

                el.classList.remove('text-info', 'time-passed', 'time-distant', 'time-upcoming', 'time-imminent');

                if (diffMinutes < 0) {
                    el.classList.add('time-passed');
                } else if (diffMinutes <= 15) {
                    el.classList.add('time-imminent');
                } else if (diffMinutes <= 60) {
                    el.classList.add('time-upcoming');
                } else {
                    el.classList.add('time-distant');
                }
            });
        }
        if (activeTagFilterTerms.length > 0) {
            applyTagAgendaFilter(activeTagFilterTerms);
        }

        document.addEventListener('DOMContentLoaded', () => {
            updateTimeBadgeProximity();
            setInterval(updateTimeBadgeProximity, 30000);
        });

        let shiftRibbonTimer = null;

        function showShiftRibbon(message) {
            const container = document.getElementById('shift-ribbon-container');
            const textEl = document.getElementById('shift-ribbon-text');
            if (!container || !textEl) return;

            textEl.textContent = message;
            container.style.display = 'block';

            if (shiftRibbonTimer) clearTimeout(shiftRibbonTimer);
            shiftRibbonTimer = setTimeout(hideShiftRibbon, 6000);
        }

        function hideShiftRibbon() {
            const container = document.getElementById('shift-ribbon-container');
            if (container) container.style.display = 'none';
        }

        document.addEventListener('shown.bs.modal', function(e) {
            if (e.target && e.target.id === 'addTaskModal') {
                const descInput = document.getElementById('task-desc');
                if (descInput) descInput.focus();
            } else if (e.target && e.target.id === 'editTaskModal') {
                const editDescInput = document.getElementById('edit-task-desc');
                if (editDescInput) {
                    editDescInput.focus();
                    const len = editDescInput.value.length;
                    editDescInput.setSelectionRange(len, len);
                }
            }
        });

        function refreshDashboard() {
            disposeTooltips();
            fetch('/partial')
                .then(res => {
                    if (res.ok) return res.text();
                    throw new Error('Partial refresh failed');
                })
                .then(html => {
                    const container = document.getElementById('dashboard-content');
                    if (container) {
                        container.innerHTML = html;
                        initTooltips();
                        updateTimeBadgeProximity();
                        if (activeTagFilterTerms.length > 0) {
                            applyTagAgendaFilter(activeTagFilterTerms);
                        }
                    }
                })
                .catch(err => console.error("Auto-refresh error:", err));
        }

        document.addEventListener('click', function(e) {
            const btn = e.target.closest('button');
            if (btn) {
                const tooltip = bootstrap.Tooltip.getInstance(btn);
                if (tooltip) tooltip.hide();
            }
        });

        document.addEventListener('DOMContentLoaded', function() {
            const rollingInput = document.getElementById('rollingWeeksInput');
            const dailyWeeksBackInput = document.getElementById('dailyWeeksBackInput');
            const stepMonthsBackInput = document.getElementById('stepMonthsBackInput');
            const waterMonthsBackInput = document.getElementById('waterMonthsBackInput');
            const statsModal = document.getElementById('statsModal');
            const socialMonthsBackInput = document.getElementById('socialMonthsBackInput');
            let rawVelocityData = { weeks: [], points: [], daily_points: [], monthly_steps: [], monthly_water: [], monthly_social: [] };

            const SAVED_ROLLING_KEY = 'fib_velocity_rolling_weeks';
            const savedRolling = localStorage.getItem(SAVED_ROLLING_KEY);
            rollingInput.value = savedRolling ? savedRolling : 2;

            rollingInput.addEventListener('change', function() {
                let val = parseInt(this.value) || 2;
                if (val < 1) val = 1;
                this.value = val;
                localStorage.setItem(SAVED_ROLLING_KEY, val);
                renderVelocityChart();
            });

            dailyWeeksBackInput.addEventListener('change', function() {
                let val = parseInt(this.value) || 1;
                const maxWeeks = Math.max(rawVelocityData.weeks.length, 1);
                if (val < 1) val = 1;
                if (val > maxWeeks) val = maxWeeks;
                this.value = val;
                renderDailyChart();
            });

            statsModal.addEventListener('show.bs.modal', function() {
                dailyWeeksBackInput.value = 1;
                if (stepMonthsBackInput) stepMonthsBackInput.value = 1;
                if (waterMonthsBackInput) waterMonthsBackInput.value = 1;
                if (socialMonthsBackInput) socialMonthsBackInput.value = 1;
                fetch('/api/fib_velocity')
                    .then(res => res.json())
                    .then(data => {
                        rawVelocityData = data;
                        const maxWeeks = Math.max((data.weeks || []).length, 1);
                        dailyWeeksBackInput.max = maxWeeks;
                        if (stepMonthsBackInput) {
                            stepMonthsBackInput.max = Math.max((data.monthly_steps || []).length, 1);
                        }
                        if (waterMonthsBackInput) {
                            waterMonthsBackInput.max = Math.max((data.monthly_water || []).length, 1);
                        }
                        if (socialMonthsBackInput) {
                            socialMonthsBackInput.max = Math.max((data.monthly_social || []).length, 1);
                        }
                        renderMonthlySocialRibbon();
                        renderVelocityChart();
                        renderDailyChart();
                        renderMonthlyStepRibbon();
                        renderMonthlyWaterRibbon();
                    })
                    .catch(err => console.error('Error fetching velocity stats:', err));
            });

            function drawGridLines(svg, width, height, padding, maxVal) {
                const gridSteps = 4;
                for (let i = 0; i <= gridSteps; i++) {
                    const gridVal = Math.round((maxVal / gridSteps) * i);
                    const yPos = height - padding - ((gridVal / maxVal) * (height - 2 * padding));

                    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                    line.setAttribute('x1', padding);
                    line.setAttribute('y1', yPos);
                    line.setAttribute('x2', width - padding);
                    line.setAttribute('y2', yPos);
                    line.setAttribute('stroke', '#334155');
                    line.setAttribute('stroke-dasharray', '3 3');
                    svg.appendChild(line);

                    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                    text.setAttribute('x', padding - 8);
                    text.setAttribute('y', yPos + 4);
                    text.setAttribute('fill', '#94a3b8');
                    text.setAttribute('font-size', '10');
                    text.setAttribute('text-anchor', 'end');
                    text.textContent = gridVal;
                    svg.appendChild(text);
                }
            }

            function renderMonthlySocialRibbon() {
                const monthlySocial = rawVelocityData.monthly_social || [];
                const socialMonthLabel = document.getElementById('socialMonthLabel');
                const socialFractionText = document.getElementById('socialFractionText');
                const socialMonthlyPct = document.getElementById('socialMonthlyPct');

                if (monthlySocial.length === 0) {
                    if (socialMonthLabel) socialMonthLabel.textContent = 'No closed months';
                    if (socialFractionText) socialFractionText.textContent = '0 / 30 days';
                    if (socialMonthlyPct) socialMonthlyPct.textContent = '0%';
                    return;
                }

                const monthsBack = Math.min(Math.max(parseInt(socialMonthsBackInput.value) || 1, 1), monthlySocial.length);
                socialMonthsBackInput.value = monthsBack;
                const targetIdx = monthlySocial.length - monthsBack;
                const entry = monthlySocial[targetIdx];

                if (socialMonthLabel) socialMonthLabel.textContent = entry.label;
                if (socialFractionText) socialFractionText.textContent = `${entry.yes_days} / ${entry.total_days} days`;
                if (socialMonthlyPct) socialMonthlyPct.textContent = `${entry.percentage}%`;
            }

            if (socialMonthsBackInput) {
                socialMonthsBackInput.addEventListener('change', renderMonthlySocialRibbon);
            }

            function renderMonthlyStepRibbon() {
                const monthlySteps = rawVelocityData.monthly_steps || [];
                const stepMonthLabel = document.getElementById('stepMonthLabel');
                const stepFractionText = document.getElementById('stepFractionText');
                const stepMonthlyPct = document.getElementById('stepMonthlyPct');

                if (monthlySteps.length === 0) {
                    if (stepMonthLabel) stepMonthLabel.textContent = 'No closed months';
                    if (stepFractionText) stepFractionText.textContent = '0 / 30 days';
                    if (stepMonthlyPct) stepMonthlyPct.textContent = '0%';
                    return;
                }

                // 1 = N-1 (most recent closed month), 2 = N-2, etc.
                const monthsBack = Math.min(Math.max(parseInt(stepMonthsBackInput.value) || 1, 1), monthlySteps.length);
                stepMonthsBackInput.value = monthsBack;
                const targetIdx = monthlySteps.length - monthsBack;
                const entry = monthlySteps[targetIdx];

                if (stepMonthLabel) stepMonthLabel.textContent = entry.label;
                if (stepFractionText) stepFractionText.textContent = `${entry.yes_days} / ${entry.total_days} days`;
                if (stepMonthlyPct) stepMonthlyPct.textContent = `${entry.percentage}%`;
            }

            function renderMonthlyWaterRibbon() {
                const monthlyWater = rawVelocityData.monthly_water || [];
                const waterMonthLabel = document.getElementById('waterMonthLabel');
                const waterFractionText = document.getElementById('waterFractionText');
                const waterMonthlyPct = document.getElementById('waterMonthlyPct');

                if (monthlyWater.length === 0) {
                    if (waterMonthLabel) waterMonthLabel.textContent = 'No closed months';
                    if (waterFractionText) waterFractionText.textContent = '0 / 30 days';
                    if (waterMonthlyPct) waterMonthlyPct.textContent = '0%';
                    return;
                }

                const monthsBack = Math.min(Math.max(parseInt(waterMonthsBackInput.value) || 1, 1), monthlyWater.length);
                waterMonthsBackInput.value = monthsBack;
                const targetIdx = monthlyWater.length - monthsBack;
                const entry = monthlyWater[targetIdx];

                if (waterMonthLabel) waterMonthLabel.textContent = entry.label;
                if (waterFractionText) waterFractionText.textContent = `${entry.yes_days} / ${entry.total_days} days`;
                if (waterMonthlyPct) waterMonthlyPct.textContent = `${entry.percentage}%`;
            }

            if (waterMonthsBackInput) {
                waterMonthsBackInput.addEventListener('change', renderMonthlyWaterRibbon);
            }

            if (stepMonthsBackInput) {
                stepMonthsBackInput.addEventListener('change', renderMonthlyStepRibbon);
            }

            function renderVelocityChart() {
                const svg = document.getElementById('velocitySvgChart');
                svg.innerHTML = '';

                const windowSize = parseInt(rollingInput.value) || 2;
                const allWeeks = rawVelocityData.weeks || [];
                const allPoints = rawVelocityData.points || [];

                if (allWeeks.length === 0) {
                    svg.innerHTML = `<text x="300" y="100" fill="#94a3b8" text-anchor="middle" font-size="14">No completed Fibonacci tasks logged yet.</text>`;
                    document.getElementById('statWindowTotal').textContent = '0 pts';
                    document.getElementById('statWindowAvg').textContent = '0 pts';
                    return;
                }

                const displayWeeks = allWeeks.slice(-windowSize);
                const displayPoints = allPoints.slice(-windowSize);

                const windowTotal = displayPoints.reduce((a, b) => a + b, 0);
                const windowAvg = (windowTotal / (displayPoints.length || 1)).toFixed(1);

                document.getElementById('statWindowTotal').textContent = `${windowTotal} pts`;
                document.getElementById('statWindowAvg').textContent = `${windowAvg} pts`;

                const width = 600;
                const height = 200;
                const padding = 36;
                const maxVal = Math.max(...displayPoints, 10);

                drawGridLines(svg, width, height, padding, maxVal);

                const getX = (idx) => {
                    if (displayWeeks.length === 1) return width / 2;
                    return padding + (idx * (width - 2 * padding) / (displayWeeks.length - 1));
                };

                const getY = (val) => {
                    return height - padding - (val * (height - 2 * padding) / maxVal);
                };

                let pathD = '';
                const pointsArray = [];

                displayPoints.forEach((val, idx) => {
                    const x = getX(idx);
                    const y = getY(val);
                    pointsArray.push({ x, y, val, label: displayWeeks[idx] });
                    pathD += (idx === 0 ? `M ${x} ${y}` : ` L ${x} ${y}`);
                });

                if (displayPoints.length > 1) {
                    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                    path.setAttribute('d', pathD);
                    path.setAttribute('fill', 'none');
                    path.setAttribute('stroke', '#38bdf8');
                    path.setAttribute('stroke-width', '3');
                    svg.appendChild(path);
                }

                pointsArray.forEach(pt => {
                    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
                    circle.setAttribute('cx', pt.x);
                    circle.setAttribute('cy', pt.y);
                    circle.setAttribute('r', '5');
                    circle.setAttribute('fill', '#0284c7');
                    circle.setAttribute('stroke', '#38bdf8');
                    circle.setAttribute('stroke-width', '2');
                    svg.appendChild(circle);

                    const valText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                    valText.setAttribute('x', pt.x);
                    valText.setAttribute('y', pt.y - 10);
                    valText.setAttribute('fill', '#38bdf8');
                    valText.setAttribute('font-size', '11');
                    valText.setAttribute('font-weight', 'bold');
                    valText.setAttribute('text-anchor', 'middle');
                    valText.textContent = pt.val;
                    svg.appendChild(valText);

                    const xText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                    xText.setAttribute('x', pt.x);
                    xText.setAttribute('y', height - 10);
                    xText.setAttribute('fill', '#94a3b8');
                    xText.setAttribute('font-size', '10');
                    xText.setAttribute('text-anchor', 'middle');
                    xText.textContent = pt.label;
                    svg.appendChild(xText);
                });
            }

            function renderDailyChart() {
                const svg = document.getElementById('dailyVelocitySvgChart');
                svg.innerHTML = '';

                const allWeeks = rawVelocityData.weeks || [];
                const allDaily = rawVelocityData.daily_points || [];
                const rangeLabel = document.getElementById('dailyWeekRangeLabel');

                if (allWeeks.length === 0 || allDaily.length === 0) {
                    svg.innerHTML = `<text x="300" y="100" fill="#94a3b8" text-anchor="middle" font-size="14">No daily Fibonacci data available.</text>`;
                    document.getElementById('statDailyWeekTotal').textContent = '0 pts';
                    document.getElementById('statDailyWeekAvg').textContent = '0 pts';
                    if (rangeLabel) rangeLabel.textContent = '';
                    return;
                }

                // 1 = last closed week (index -1), 2 = two weeks back (index -2), etc.
                const weeksBack = Math.min(Math.max(parseInt(dailyWeeksBackInput.value) || 1, 1), allWeeks.length);
                const targetIdx = allWeeks.length - weeksBack;
                const sundayLabel = allWeeks[targetIdx];
                const weekDays = allDaily[targetIdx] || [0, 0, 0, 0, 0, 0, 0];

                if (rangeLabel) {
                    rangeLabel.textContent = weeksBack === 1
                        ? `(Week ending ${sundayLabel} • Last Week)`
                        : `(Week ending ${sundayLabel} • ${weeksBack} wks back)`;
                }

                const weekTotal = weekDays.reduce((a, b) => a + b, 0);
                const dailyAvg = (weekTotal / 7).toFixed(1);
                document.getElementById('statDailyWeekTotal').textContent = `${weekTotal} pts`;
                document.getElementById('statDailyWeekAvg').textContent = `${dailyAvg} pts`;

                const width = 600;
                const height = 200;
                const padding = 36;
                const maxVal = Math.max(...weekDays, 8);

                drawGridLines(svg, width, height, padding, maxVal);

                // Compute exact M/D dates for Mon..Sun from sundayLabel ("MM/DD")
                const [sunM, sunD] = sundayLabel.split('/').map(Number);
                const now = new Date();
                const sunYear = sunM > (now.getMonth() + 1) ? now.getFullYear() - 1 : now.getFullYear();
                const sundayDate = new Date(sunYear, sunM - 1, sunD);
                const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

                const plotWidth = width - 2 * padding;
                const slotWidth = plotWidth / 7;
                const barWidth = Math.min(slotWidth * 0.55, 42);

                weekDays.forEach((val, idx) => {
                    const dayDate = new Date(sundayDate);
                    dayDate.setDate(sundayDate.getDate() - (6 - idx));
                    const dateShort = `${dayDate.getMonth() + 1}/${dayDate.getDate()}`;

                    const centerX = padding + (idx + 0.5) * slotWidth;
                    const barX = centerX - (barWidth / 2);
                    const barH = val > 0 ? Math.max((val / maxVal) * (height - 2 * padding), 3) : 2;
                    const barY = (height - padding) - barH;

                    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
                    rect.setAttribute('x', barX.toFixed(1));
                    rect.setAttribute('y', barY.toFixed(1));
                    rect.setAttribute('width', barWidth.toFixed(1));
                    rect.setAttribute('height', barH.toFixed(1));
                    rect.setAttribute('rx', '3');
                    rect.setAttribute('fill', val > 0 ? '#10b981' : '#1e293b');
                    rect.setAttribute('stroke', val > 0 ? '#34d399' : '#334155');
                    rect.setAttribute('stroke-width', '1');
                    svg.appendChild(rect);

                    // Value label above bar
                    const valText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                    valText.setAttribute('x', centerX);
                    valText.setAttribute('y', barY - 6);
                    valText.setAttribute('fill', val > 0 ? '#34d399' : '#64748b');
                    valText.setAttribute('font-size', '11');
                    valText.setAttribute('font-weight', 'bold');
                    valText.setAttribute('text-anchor', 'middle');
                    valText.textContent = val;
                    svg.appendChild(valText);

                    // X-axis tick label ("Mon 11/02")
                    const xText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                    xText.setAttribute('x', centerX);
                    xText.setAttribute('y', height - 10);
                    xText.setAttribute('fill', '#94a3b8');
                    xText.setAttribute('font-size', '10');
                    xText.setAttribute('text-anchor', 'middle');
                    xText.textContent = `${dayNames[idx]} ${dateShort}`;
                    svg.appendChild(xText);
                });
            }
        });

        document.addEventListener('input', function(e) {
            const weighInput = e.target.closest('.weigh-in-input');
            if (weighInput) {
                const row = weighInput.closest('tr.task-row');
                const doneBtn = row ? row.querySelector('.btn-complete-task') : null;
                if (doneBtn) {
                    doneBtn.disabled = weighInput.value.trim().length === 0;
                }
            }

            // Also update modal subtask placeholder when description is "Weigh in" or "Add Sleep Score"
            if (e.target && (e.target.id === 'task-desc' || e.target.id === 'edit-task-desc')) {
                const normalizedDesc = e.target.value.trim().toLowerCase();
                const containerId = e.target.id === 'task-desc' ? 'subtasks-container' : 'edit-subtasks-container';
                const customPlaceholder = normalizedDesc === 'weigh in'
                    ? 'add weight'
                    : (normalizedDesc === 'add sleep score' ? 'add sleep score' : 'Subtask description or song link...');
                document.querySelectorAll(`#${containerId} .subtask-input`).forEach(inp => {
                    inp.placeholder = customPlaceholder;
                });
            }
        });

        document.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' && e.target.closest('.weigh-in-input')) {
                e.preventDefault();
                const row = e.target.closest('tr.task-row');
                const doneBtn = row ? row.querySelector('.btn-complete-task') : null;
                if (doneBtn && !doneBtn.disabled) {
                    doneBtn.click();
                }
            }
        });

        document.addEventListener('keydown', function(e) {
            if (e.key === '[') {
                const target = e.target;
                if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) {
                    if (target.selectionStart !== undefined && target.selectionStart !== target.selectionEnd) {
                        e.preventDefault();

                        const start = target.selectionStart;
                        const end = target.selectionEnd;
                        const selectedText = target.value.substring(start, end);
                        const replacement = `[${selectedText}]()`;

                        target.value = target.value.substring(0, start) + replacement + target.value.substring(end);

                        const cursorPosition = start + selectedText.length + 3;
                        target.setSelectionRange(cursorPosition, cursorPosition);
                        target.dispatchEvent(new Event('input', { bubbles: true }));
                    }
                }
            }
        });

        document.addEventListener('visibilitychange', function() {
            if (document.visibilityState === 'visible') {
                refreshDashboard();
                if (evtSource && evtSource.readyState === EventSource.CLOSED) {
                    connectSSE();
                }
            }
        });

        function scheduleMidnightRefresh() {
            const now = new Date();
            const nextRefresh = new Date();
            nextRefresh.setHours(0, 10, 0, 0);

            if (now >= nextRefresh) {
                nextRefresh.setDate(nextRefresh.getDate() + 1);
            }

            const msUntilRefresh = nextRefresh.getTime() - now.getTime();
            setTimeout(() => {
                refreshDashboard();
                setInterval(refreshDashboard, 24 * 60 * 60 * 1000);
            }, msUntilRefresh);
        }

        function initTooltips() {
            const tooltipTriggerList = document.querySelectorAll('[data-bs-toggle="tooltip"]');
            [...tooltipTriggerList].map(tooltipTriggerEl => bootstrap.Tooltip.getOrCreateInstance(tooltipTriggerEl));
        }

        document.addEventListener("DOMContentLoaded", function() {
            initTooltips();
            scheduleMidnightRefresh();
            connectSSE();
        });

        function connectSSE() {
            evtSource = new EventSource("/stream");

            evtSource.onmessage = function(e) {
                if (e.data === "reload") {
                    fetch('/partial')
                        .then(res => res.text())
                        .then(html => {
                            const container = document.getElementById('dashboard-content');
                            if (container) {
                                container.innerHTML = html;
                                initTooltips();
                                updateTimeBadgeProximity();
                            }
                        });
                }
            };

            evtSource.onerror = function() {
                const badge = document.getElementById('status-badge');
                if (badge) {
                    badge.textContent = "Sync Reconnecting...";
                    badge.className = "badge bg-outline-light border text-warning";
                }
                evtSource.close();
                setTimeout(connectSSE, 3000);
            };
        }

        // Function helper to create a subtask row input element
        function createSubtaskInputRow(value = '') {
            const row = document.createElement('div');
            row.className = 'input-group input-group-sm mb-1 subtask-row';
            
            const span = document.createElement('span');
            span.className = 'input-group-text bg-dark border-secondary text-secondary';
            span.textContent = '↳';

            const input = document.createElement('input');
            input.type = 'text';
            input.className = 'form-control bg-dark text-light border-secondary subtask-input';
            input.setAttribute('list', 'historical-obsidian-links');
            input.placeholder = 'Subtask description or song link...';
            input.value = value;

            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'btn btn-outline-danger btn-remove-subtask';
            btn.textContent = '✕';

            row.appendChild(span);
            row.appendChild(input);
            row.appendChild(btn);

            return row;
        }

        function generateStepSubtasks(descriptionText) {
            const match = (descriptionText || '').replace(/,/g, '').match(/(\d+(?:\.\d+)?)/);
            if (!match) return [];

            const target = parseFloat(match[1]);
            if (isNaN(target) || target < 300) return [];

            const milestones = [];
            let current = 0;

            while ((target - current) >= 300) {
                current = current + (target - current) / 2;
                // Preserve exact .5 or truncate to 1 decimal place (e.g., 10656.25 -> 10656.2)
                const formatted = Number.isInteger(current)
                    ? String(current)
                    : String(Math.floor(current * 10) / 10);
                milestones.push(`Walk ${formatted}`);
            }

            return milestones;
        }

        document.addEventListener('click', function(e) {
            if (e.target.closest('button')) {
                const shiftBtn = e.target.closest('.btn-shift-task');
                if (shiftBtn) {
                    shiftBtn.disabled = true;
                    fetch('/shift_task', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ raw_line: shiftBtn.getAttribute('data-raw') })
                    })
                    .then(res => res.json())
                    .then(data => {
                        if (data && data.message) {
                            showShiftRibbon(data.message);
                        }
                    });
                    return;
                }

                const subtaskBtn = e.target.closest('.btn-complete-subtask');
                if (subtaskBtn) {
                    fetch('/complete_subtask', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ 
                            parent_title: subtaskBtn.getAttribute('data-parent'), 
                            subtask: subtaskBtn.getAttribute('data-subtask'),
                            preserve_subtasks: subtaskBtn.getAttribute('data-preserve') === 'true'
                        })
                    });
                    return;
                }

                const taskBtn = e.target.closest('.btn-complete-task');
                if (taskBtn) {
                    if (taskBtn.disabled) return;
                    const row = taskBtn.closest('tr.task-row');
                    const weighInput = row ? row.querySelector('.weigh-in-input') : null;
                    const weightVal = weighInput ? weighInput.value.trim() : '';

                    if (weighInput && !weightVal) return;
                    taskBtn.disabled = true;

                    fetch('/complete_task', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ 
                            raw_line: taskBtn.getAttribute('data-raw'),
                            subtask_entry: weightVal || null
                        })
                    });
                    return;
                }

                const uncompleteBtn = e.target.closest('.btn-uncomplete-task');
                if (uncompleteBtn) {
                    const tooltip = bootstrap.Tooltip.getInstance(uncompleteBtn);
                    if (tooltip) tooltip.hide();

                    fetch('/uncomplete_task', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            item: uncompleteBtn.getAttribute('data-item')
                        })
                    });
                    return;
                }

                const makeTodayBtn = e.target.closest('.btn-make-today');
                if (makeTodayBtn) {
                    fetch('/make_today', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ raw_line: makeTodayBtn.getAttribute('data-raw') })
                    });
                    return;
                }

                const deleteBtn = e.target.closest('.btn-delete-task');
                if (deleteBtn) {
                    const tooltip = bootstrap.Tooltip.getInstance(deleteBtn);
                    if (tooltip) tooltip.hide();

                    fetch('/delete_task', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ raw_line: deleteBtn.getAttribute('data-raw') })
                    });
                    return;
                }

                const moveBottomBtn = e.target.closest('.btn-move-bottom');
                if (moveBottomBtn) {
                    const tooltip = bootstrap.Tooltip.getInstance(moveBottomBtn);
                    if (tooltip) tooltip.hide();

                    fetch('/move_to_bottom', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ raw_line: moveBottomBtn.getAttribute('data-raw') })
                    });
                    return;
                }

                return;
            }

            const taskRow = e.target.closest('.task-row');
            if (taskRow && !e.target.closest('.tag-filter-pill')) {
                fetch('/toggle_focus', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ raw_line: taskRow.getAttribute('data-raw') })
                });
            }
        });

        document.addEventListener('click', function(e) {
            const editBtn = e.target.closest('.btn-edit-task');
            if (editBtn) {
                const tooltip = bootstrap.Tooltip.getInstance(editBtn);
                if (tooltip) tooltip.hide();

                const oldRawEl = document.getElementById('edit-old-raw');
                const dateEl = document.getElementById('edit-task-date');
                const timeEl = document.getElementById('edit-task-time');
                const typeEl = document.getElementById('edit-task-type');
                const descEl = document.getElementById('edit-task-desc');
                const tagsEl = document.getElementById('edit-task-tags-input');
                const editFibEl = document.getElementById('edit-task-fib-score');
                const editPreserveEl = document.getElementById('edit-task-preserve-subtasks');
                const tagsList = (editBtn.getAttribute('data-tags') || '').split(/\s+/);
                const fibTag = tagsList.find(t => t.toLowerCase().startsWith('fib:'));
                const editMotiveEl = document.getElementById('edit-task-motive');
                const editMotiveCollapseEl = document.getElementById('editMotiveCollapse');
                const editMaterialsEl = document.getElementById('edit-task-materials');
                const editMaterialsCollapseEl = document.getElementById('editMaterialsCollapse');
                if (editMaterialsEl) {
                    const materialsVal = editBtn.getAttribute('data-materials') || '';
                    editMaterialsEl.value = materialsVal;
                    if (editMaterialsCollapseEl) {
                        const bsCollapse = bootstrap.Collapse.getOrCreateInstance(editMaterialsCollapseEl, { toggle: false });
                        materialsVal.trim() ? bsCollapse.show() : bsCollapse.hide();
                    }
                }
                if (editMotiveEl) {
                    const motiveVal = editBtn.getAttribute('data-motive') || '';
                    editMotiveEl.value = motiveVal;
                    if (editMotiveCollapseEl) {
                        const bsCollapse = bootstrap.Collapse.getOrCreateInstance(editMotiveCollapseEl, { toggle: false });
                        motiveVal.trim() ? bsCollapse.show() : bsCollapse.hide();
                    }
                }
                if (editFibEl) {
                    editFibEl.value = fibTag ? fibTag.split(':')[1] : '';
                }

                const hasPreserveTag = tagsList.some(t => ['preserve_subtasks', 'keep_subtasks'].includes(t.toLowerCase()));
                if (editPreserveEl) {
                    editPreserveEl.checked = hasPreserveTag;
                }

                if (!oldRawEl || !dateEl || !typeEl || !descEl || !tagsEl) {
                    return;
                }

                oldRawEl.value = editBtn.getAttribute('data-raw') || '';
                dateEl.value = editBtn.getAttribute('data-date') || '';
                if (timeEl) {
                    const rawTimeAttr = (editBtn.getAttribute('data-time') || '').trim();
                    const cleanedTime = rawTimeAttr
                        .replace(/^\d{1,2}\/\d{1,2}(?:\/\d{2,4})?\s*/, '')
                        .replace(/^Flexible$/i, '')
                        .trim();
                    timeEl.value = cleanedTime;
                }
                typeEl.value = editBtn.getAttribute('data-symbol') || '*';
                descEl.value = editBtn.getAttribute('data-title') || '';
                
                tagsEl.value = tagsList.filter(t => 
                    !t.toLowerCase().startsWith('fib:') && 
                    !['preserve_subtasks', 'keep_subtasks'].includes(t.toLowerCase())
                ).join(' ');

                const subtasksContainer = document.getElementById('edit-subtasks-container');
                if (subtasksContainer) {
                    subtasksContainer.innerHTML = '';
                    const subtasks = JSON.parse(editBtn.getAttribute('data-subtasks') || '[]');
                    
                    if (subtasks.length > 0) {
                        subtasks.forEach(sub => {
                            subtasksContainer.appendChild(createSubtaskInputRow(sub));
                        });
                    } else {
                        subtasksContainer.appendChild(createSubtaskInputRow());
                    }
                }

                const modalEl = document.getElementById('editTaskModal');
                if (modalEl) {
                    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
                    modal.show();
                }
                return;
            }
        });

        document.addEventListener('click', function(e) {
            if (e.target && (e.target.id === 'btn-add-subtask-field' || e.target.id === 'btn-add-edit-subtask-field')) {
                const containerId = e.target.id === 'btn-add-subtask-field' ? 'subtasks-container' : 'edit-subtasks-container';
                const container = document.getElementById(containerId);
                if (container) {
                    const newRow = createSubtaskInputRow();
                    container.appendChild(newRow);
                    newRow.querySelector('input').focus();
                }
                return;
            }

            if (e.target && (e.target.id === 'btn-calc-steps-edit' || e.target.id === 'btn-calc-steps-add')) {
                const isEdit = e.target.id === 'btn-calc-steps-edit';
                const descEl = document.getElementById(isEdit ? 'edit-task-desc' : 'task-desc');
                const container = document.getElementById(isEdit ? 'edit-subtasks-container' : 'subtasks-container');

                if (!descEl || !container) return;

                const milestones = generateStepSubtasks(descEl.value);
                if (milestones.length === 0) {
                    descEl.classList.add('is-invalid');
                    descEl.focus();
                    return;
                }

                descEl.classList.remove('is-invalid');
                container.innerHTML = '';
                milestones.forEach(stepLabel => {
                    container.appendChild(createSubtaskInputRow(stepLabel));
                });
                return;
            }

            const removeBtn = e.target.closest('.btn-remove-subtask');
            if (removeBtn) {
                const row = removeBtn.closest('.subtask-row');
                if (row) row.remove();
                return;
            }
        });

        document.addEventListener('click', function(e) {
            if (e.target && e.target.id === 'btn-save-task') {
                const dateVal = document.getElementById('task-date').value;
                const timeVal = (document.getElementById('task-time')?.value || '').trim();
                const symbol = document.getElementById('task-type').value;
                const description = document.getElementById('task-desc').value.trim();
                const rawTags = document.getElementById('task-tags-input').value.trim();
                const fibScore = document.getElementById('task-fib-score').value;
                const preserveSubtasks = document.getElementById('task-preserve-subtasks')?.checked;
                const motive = (document.getElementById('task-motive')?.value || '').trim();
                const materials = (document.getElementById('task-materials')?.value || '').trim();

                if (!description) {
                    document.getElementById('task-desc').classList.add('is-invalid');
                    return;
                }

                let tags = rawTags ? rawTags.split(/\s+/).map(t => t.replace(/^#/, '')) : [];
                if (fibScore) tags.push(`fib:${fibScore}`);
                if (preserveSubtasks) tags.push('preserve_subtasks');

                const subtaskInputs = document.querySelectorAll('#subtasks-container .subtask-input');
                const subtasks = Array.from(subtaskInputs)
                    .map(input => input.value.trim())
                    .filter(val => val.length > 0);
                fetch('/add_task', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ date: dateVal, time: timeVal, symbol, description, tags, motive, materials, subtasks })
                }).then(res => {
                    if (res.ok) {
                        const modalEl = document.getElementById('addTaskModal');
                        const modal = bootstrap.Modal.getInstance(modalEl);
                        modalSavingState.addTaskModal = true;
                        if (modal) modal.hide();
                        document.getElementById('create-task-form').reset();

                        document.getElementById('subtasks-container').innerHTML = `
                            <div class="input-group input-group-sm mb-1 subtask-row">
                                <span class="input-group-text bg-dark border-secondary text-secondary">↳</span>
                                <input type="text" class="form-control bg-dark text-light border-secondary subtask-input" placeholder="Subtask description">
                                <button type="button" class="btn btn-outline-danger btn-remove-subtask">✕</button>
                            </div>
                        `;
                    }
                    const subtasksContainer = document.getElementById('subtasks-container');
                    if (subtasksContainer) {
                        subtasksContainer.innerHTML = '';
                        subtasksContainer.appendChild(createSubtaskInputRow());
                    }
                });
            }
        });

        document.addEventListener('show.bs.modal', function(e) {
            if (e.target && e.target.id === 'addTaskModal') {
                const addMaterialsEl = document.getElementById('task-materials');
                const addMaterialsCollapseEl = document.getElementById('addMaterialsCollapse');
                if (addMaterialsEl) addMaterialsEl.value = '';
                if (addMaterialsCollapseEl) {
                    bootstrap.Collapse.getOrCreateInstance(addMaterialsCollapseEl, { toggle: false }).hide();
                }
                const form = document.getElementById('create-task-form');
                if (form) form.reset();

                const dateInput = document.getElementById('task-date');
                if (dateInput) {
                    const today = new Date();
                    const year = today.getFullYear();
                    const month = String(today.getMonth() + 1).padStart(2, '0');
                    const day = String(today.getDate()).padStart(2, '0');
                    dateInput.value = `${year}-${month}-${day}`;
                }

                const container = document.getElementById('subtasks-container');
                if (container) {
                    container.innerHTML = `
                        <div class="input-group input-group-sm mb-1 subtask-row">
                            <span class="input-group-text bg-dark border-secondary text-secondary">↳</span>
                            <input type="text" class="form-control bg-dark text-light border-secondary subtask-input" placeholder="Subtask description">
                            <button type="button" class="btn btn-outline-danger btn-remove-subtask">✕</button>
                        </div>
                    `;
                }
            }
            const container = document.getElementById('subtasks-container');
            if (container) {
                container.innerHTML = '';
                container.appendChild(createSubtaskInputRow());
            }
        });

        document.addEventListener('click', function(e) {
            if (e.target && e.target.id === 'btn-update-task') {
                const oldRaw = document.getElementById('edit-old-raw').value;
                const dateVal = document.getElementById('edit-task-date').value;
                const timeVal = (document.getElementById('edit-task-time')?.value || '').trim();
                const symbol = document.getElementById('edit-task-type').value;
                const description = document.getElementById('edit-task-desc').value.trim();
                const rawTags = document.getElementById('edit-task-tags-input').value.trim();
                const fibScore = document.getElementById('edit-task-fib-score').value;
                const preserveSubtasks = document.getElementById('edit-task-preserve-subtasks')?.checked;
                const motive = (document.getElementById('edit-task-motive')?.value || '').trim();
                const materials = (document.getElementById('edit-task-materials')?.value || '').trim();

                if (!description) {
                    document.getElementById('edit-task-desc').classList.add('is-invalid');
                    return;
                }

                let tags = rawTags ? rawTags.split(/\s+/).map(t => t.replace(/^#/, '')) : [];
                if (fibScore) tags.push(`fib:${fibScore}`);
                if (preserveSubtasks) tags.push('preserve_subtasks');

                const subtaskInputs = document.querySelectorAll('#edit-subtasks-container .subtask-input');
                const subtasks = Array.from(subtaskInputs)
                    .map(input => input.value.trim())
                    .filter(val => val.length > 0);

                fetch('/edit_task', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ 
                        old_raw: oldRaw, 
                        date: dateVal, 
                        time: timeVal,
                        symbol: symbol, 
                        description: description, 
                        tags: tags, 
                        motive: motive,
                        materials: materials,
                        subtasks: subtasks 
                    })
                }).then(res => {
                    if (res.ok) {
                        const modalEl = document.getElementById('editTaskModal');
                        const modal = bootstrap.Modal.getInstance(modalEl);
                        modalSavingState.editTaskModal = true;
                        if (modal) modal.hide();
                    }
                });
                return;
            }
        });
    </script>

    <!-- Task Creation Modal -->
    <div class="modal fade" id="addTaskModal" tabindex="-1" aria-labelledby="addTaskModalLabel" aria-hidden="true">
        <div class="modal-dialog modal-dialog-centered">
            <div class="modal-content bg-dark text-light border border-secondary shadow-lg">
                <div class="modal-header border-secondary">
                    <h5 class="modal-title fs-6 fw-bold text-info" id="addTaskModalLabel">📌 Create Scheduled Task</h5>
                </div>
                <div class="modal-body">
                    <form id="create-task-form">
                        <div class="mb-3">
                            <div class="form-check form-switch mb-3">
                                <input class="form-check-input" type="checkbox" role="switch" id="task-preserve-subtasks" checked>
                                <label class="form-check-label text-secondary small fw-bold" for="task-preserve-subtasks">
                                    Keep completed subtasks in # Done
                                </label>
                            </div>
                        </div>

                        <div class="row g-2 mb-3">
                            <div class="col-7">
                                <label class="form-label text-secondary small fw-bold">SCHEDULED DATE</label>
                                <input type="date" class="form-control bg-dark text-light border-secondary" id="task-date">
                            </div>
                            <div class="col-5">
                                <label class="form-label text-secondary small fw-bold">TIME (Optional)</label>
                                <input type="text" class="form-control bg-dark text-light border-secondary" id="task-time" placeholder="e.g. 18:00">
                            </div>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">TASK TYPE</label>
                            <select class="form-select bg-dark text-light border-secondary" id="task-type">
                                <option value="*" selected>* Fluid Task (Default)</option>
                                <option value="!">! Strong Commitment</option>
                                <option value="?">? Arbitrary / Optional</option>
                            </select>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">TASK DESCRIPTION</label>
                            <input type="text" class="form-control bg-dark text-light border-secondary" id="task-desc" placeholder="e.g. Review pull request" required autocomplete="off">
                        </div>

                        <div class="row g-2 mb-3">
                            <div class="col-8">
                                <label class="form-label text-secondary small fw-bold">TAGS (Type or select historical)</label>
                                <input type="text" class="form-control bg-dark text-light border-secondary" id="task-tags-input" list="historical-tags-list" placeholder="e.g. priority work">
                            </div>
                            <div class="col-4">
                                <label class="form-label text-secondary small fw-bold">FIB SCORE</label>
                                <select class="form-select bg-dark text-light border-secondary" id="task-fib-score">
                                    <option value="" selected>None</option>
                                    <option value="0">0 pts</option>
                                    <option value="1">1 pt</option>
                                    <option value="2">2 pts</option>
                                    <option value="3">3 pts</option>
                                    <option value="5">5 pts</option>
                                    <option value="8">8 pts</option>
                                    <option value="13">13 pts</option>
                                </select>
                            </div>
                        </div>
                        <div class="mb-3">
                            <button class="btn btn-sm btn-outline-warning w-100 d-flex justify-content-between align-items-center"
                                    type="button"
                                    data-bs-toggle="collapse"
                                    data-bs-target="#addMotiveCollapse"
                                    aria-expanded="false"
                                    aria-controls="addMotiveCollapse">
                                <span>💡 Task Motive / Why (Optional)</span>
                                <span class="small text-muted">▾</span>
                            </button>
                            <div class="collapse mt-2" id="addMotiveCollapse">
                                <textarea class="form-control bg-dark text-light border-warning"
                                        id="task-motive"
                                        rows="3"
                                        placeholder="Why does this matter? Write a note to future-you when motivation dips..."></textarea>
                            </div>
                        </div>
                        <div class="mb-3">
                            <button class="btn btn-sm btn-outline-info w-100 d-flex justify-content-between align-items-center"
                                    type="button"
                                    data-bs-toggle="collapse"
                                    data-bs-target="#addMaterialsCollapse"
                                    aria-expanded="false"
                                    aria-controls="addMaterialsCollapse">
                                <span>🧰 Things Needed / Prep (Optional)</span>
                                <span class="small text-muted">▾</span>
                            </button>
                            <div class="collapse mt-2" id="addMaterialsCollapse">
                                <textarea class="form-control bg-dark text-light border-info"
                                        id="task-materials"
                                        rows="3"
                                        placeholder="Tools, files, links, or items you need on hand before starting..."></textarea>
                            </div>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold d-flex justify-content-between align-items-center">
                                <span>SUBTASKS (Optional)</span>
                                <div class="d-flex gap-1">
                                    <button type="button" class="btn btn-sm btn-outline-warning py-0 px-2 fs-7" id="btn-calc-steps-add" title="Auto-fill half-remaining step milestones">👣 Calc Steps</button>
                                    <button type="button" class="btn btn-sm btn-outline-info py-0 px-2 fs-7" id="btn-add-subtask-field">＋ Add Subtask</button>
                                </div>
                            </label>
                            <div id="subtasks-container">
                                <div class="input-group input-group-sm mb-1 subtask-row">
                                    <span class="input-group-text bg-dark border-secondary text-secondary">↳</span>
                                    <input type="text" 
                                        class="form-control bg-dark text-light border-secondary subtask-input" 
                                        list="historical-obsidian-links" 
                                        placeholder="Subtask description or song link...">
                                    <button type="button" class="btn btn-outline-danger btn-remove-subtask">✕</button>
                                </div>
                            </div>
                        </div>
                    </form>
                </div>
                <div class="modal-footer border-secondary">
                    <button type="button" class="btn btn-sm btn-outline-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="button" class="btn btn-sm btn-info text-dark fw-bold" id="btn-save-task">Save Task</button>
                </div>
            </div>
        </div>
    </div>

    <!-- Task Edit Modal -->
    <div class="modal fade" id="editTaskModal" tabindex="-1" aria-labelledby="editTaskModalLabel" aria-hidden="true">
        <div class="modal-dialog modal-dialog-centered">
            <div class="modal-content bg-dark text-light border border-secondary shadow-lg">
                <div class="modal-header border-secondary">
                    <h5 class="modal-title fs-6 fw-bold text-info" id="editTaskModalLabel">✏️ Edit Scheduled Task</h5>
                </div>
                <div class="modal-body">
                    <form id="edit-task-form">
                        <input type="hidden" id="edit-old-raw">
                        
                        <div class="mb-3">
                            <div class="form-check form-switch mb-3">
                                <input class="form-check-input" type="checkbox" role="switch" id="edit-task-preserve-subtasks">
                                <label class="form-check-label text-secondary small fw-bold" for="edit-task-preserve-subtasks">
                                    Keep completed subtasks in # Done
                                </label>
                            </div>
                        </div>

                        <div class="row g-2 mb-3">
                            <div class="col-7">
                                <label class="form-label text-secondary small fw-bold">SCHEDULED DATE</label>
                                <input type="date" class="form-control bg-dark text-light border-secondary" id="edit-task-date">
                            </div>
                            <div class="col-5">
                                <label class="form-label text-secondary small fw-bold">TIME (Optional)</label>
                                <input type="text" class="form-control bg-dark text-light border-secondary" id="edit-task-time" placeholder="e.g. 18:00">
                            </div>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">TASK TYPE</label>
                            <select class="form-select bg-dark text-light border-secondary" id="edit-task-type">
                                <option value="*">* Fluid Task (Default)</option>
                                <option value="!">! Strong Commitment</option>
                                <option value="?">? Arbitrary / Optional</option>
                            </select>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">TASK DESCRIPTION</label>
                            <input type="text" class="form-control bg-dark text-light border-secondary" id="edit-task-desc" required autocomplete="off">
                        </div>

                        <div class="mb-3">
                            <div class="row g-2 mb-3">
                                <div class="col-8">
                                    <label class="form-label text-secondary small fw-bold">TAGS</label>
                                    <input type="text" class="form-control bg-dark text-light border-secondary" id="edit-task-tags-input" list="historical-tags-list">
                                </div>
                                <div class="col-4">
                                    <label class="form-label text-secondary small fw-bold">FIB SCORE</label>
                                    <select class="form-select bg-dark text-light border-secondary" id="edit-task-fib-score">
                                        <option value="" selected>None</option>
                                        <option value="0">0 pts</option>
                                        <option value="1">1 pt</option>
                                        <option value="2">2 pts</option>
                                        <option value="3">3 pts</option>
                                        <option value="5">5 pts</option>
                                        <option value="8">8 pts</option>
                                        <option value="13">13 pts</option>
                                    </select>
                                </div>
                            </div>
                        </div>

                        <div class="mb-3">
                            <button class="btn btn-sm btn-outline-warning w-100 d-flex justify-content-between align-items-center"
                                    type="button"
                                    data-bs-toggle="collapse"
                                    data-bs-target="#editMotiveCollapse"
                                    aria-expanded="false"
                                    aria-controls="editMotiveCollapse">
                                <span>💡 Task Motive / Why (Optional)</span>
                                <span class="small text-muted">▾</span>
                            </button>
                            <div class="collapse mt-2" id="editMotiveCollapse">
                                <textarea class="form-control bg-dark text-light border-warning"
                                        id="edit-task-motive"
                                        rows="3"
                                        placeholder="Why does this matter? Write a note to future-you when motivation dips..."></textarea>
                            </div>
                        </div>
                        <div class="mb-3">
                            <button class="btn btn-sm btn-outline-info w-100 d-flex justify-content-between align-items-center"
                                    type="button"
                                    data-bs-toggle="collapse"
                                    data-bs-target="#editMaterialsCollapse"
                                    aria-expanded="false"
                                    aria-controls="editMaterialsCollapse">
                                <span>🧰 Things Needed / Prep (Optional)</span>
                                <span class="small text-muted">▾</span>
                            </button>
                            <div class="collapse mt-2" id="editMaterialsCollapse">
                                <textarea class="form-control bg-dark text-light border-info"
                                        id="edit-task-materials"
                                        rows="3"
                                        placeholder="Tools, files, links, or items you need on hand before starting..."></textarea>
                            </div>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold d-flex justify-content-between align-items-center">
                                <span>SUBTASKS</span>
                                <div class="d-flex gap-1">
                                    <button type="button" class="btn btn-sm btn-outline-warning py-0 px-2 fs-7" id="btn-calc-steps-edit" title="Auto-fill half-remaining step milestones">👣 Calc Steps</button>
                                    <button type="button" class="btn btn-sm btn-outline-info py-0 px-2 fs-7" id="btn-add-edit-subtask-field">＋ Add Subtask</button>
                                </div>
                            </label>
                            <div id="edit-subtasks-container"></div>
                        </div>
                    </form>
                </div>
                <div class="modal-footer border-secondary">
                    <button type="button" class="btn btn-sm btn-outline-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="button" class="btn btn-sm btn-info text-dark fw-bold" id="btn-update-task">Save Changes</button>
                </div>
            </div>
        </div>
    </div>
    <!-- Fibonacci Velocity Modal -->
    <div class="modal fade" id="statsModal" tabindex="-1" aria-labelledby="statsModalLabel" aria-hidden="true">
        <div class="modal-dialog modal-lg modal-dialog-centered">
            <div class="modal-content bg-slate-900 border-secondary text-light" style="background-color: #0f172a;">
                <div class="modal-header border-secondary">
                    <h5 class="modal-title d-flex align-items-center gap-2" id="statsModalLabel">
                        ⚡ Task Statistics
                    </h5>
                    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Close"></button>
                </div>
                <div class="modal-body">
                    <!-- Monthly Step Consistency Ribbon (Closed Months Only) -->
                    <div class="d-flex flex-wrap justify-content-between align-items-center mb-3 px-3 py-2 rounded border border-info-subtle gap-2" style="background-color: #162032;">
                        <div class="d-flex align-items-center gap-2">
                            <span class="fw-bold text-info small text-uppercase">👟 Monthly Step Consistency</span>
                            <span class="text-secondary">|</span>
                            <label for="stepMonthsBackInput" class="form-label mb-0 small text-secondary fw-semibold">Months Back:</label>
                            <input type="number" id="stepMonthsBackInput" class="form-control form-control-sm bg-dark text-info border-secondary text-center fw-bold" style="width: 72px;" min="1" max="24" value="1">
                            <span class="badge bg-dark border border-secondary text-light" id="stepMonthLabel">--</span>
                        </div>
                        <div class="d-flex align-items-center gap-3">
                            <span class="small text-muted" id="stepFractionText">0 / 30 days</span>
                            <span class="badge bg-info text-dark fw-bold fs-6" id="stepMonthlyPct">0%</span>
                        </div>
                    </div>
                    <!-- Monthly Water Consistency Ribbon (Closed Months Only) -->
                    <div class="d-flex flex-wrap justify-content-between align-items-center mb-3 px-3 py-2 rounded border border-primary-subtle gap-2" style="background-color: #162032;">
                        <div class="d-flex align-items-center gap-2">
                            <span class="fw-bold text-primary small text-uppercase">💧 Monthly Water Consistency</span>
                            <span class="text-secondary">|</span>
                            <label for="waterMonthsBackInput" class="form-label mb-0 small text-secondary fw-semibold">Months Back:</label>
                            <input type="number" id="waterMonthsBackInput" class="form-control form-control-sm bg-dark text-primary border-secondary text-center fw-bold" style="width: 72px;" min="1" max="24" value="1">
                            <span class="badge bg-dark border border-secondary text-light" id="waterMonthLabel">--</span>
                        </div>
                        <div class="d-flex align-items-center gap-3">
                            <span class="small text-muted" id="waterFractionText">0 / 30 days</span>
                            <span class="badge bg-primary text-light fw-bold fs-6" id="waterMonthlyPct">0%</span>
                        </div>
                    </div>

                    <!-- Monthly Social Consistency Ribbon (Closed Months Only) -->
                    <div class="d-flex flex-wrap justify-content-between align-items-center mb-3 px-3 py-2 rounded border border-success-subtle gap-2" style="background-color: #162032;">
                        <div class="d-flex align-items-center gap-2">
                            <span class="fw-bold text-success small text-uppercase">🤝 Monthly Social Consistency</span>
                            <span class="text-secondary">|</span>
                            <label for="socialMonthsBackInput" class="form-label mb-0 small text-secondary fw-semibold">Months Back:</label>
                            <input type="number" id="socialMonthsBackInput" class="form-control form-control-sm bg-dark text-success border-secondary text-center fw-bold" style="width: 72px;" min="1" max="24" value="1">
                            <span class="badge bg-dark border border-secondary text-light" id="socialMonthLabel">--</span>
                        </div>
                        <div class="d-flex align-items-center gap-3">
                            <span class="small text-muted" id="socialFractionText">0 / 30 days</span>
                            <span class="badge bg-success text-light fw-bold fs-6" id="socialMonthlyPct">0%</span>
                        </div>
                    </div>

                    <!-- Top Chart: Weekly Rolling Trend -->
                    <div class="d-flex justify-content-between align-items-center mb-2 bg-slate-800 p-2 rounded border border-secondary" style="background-color: #1e293b;">
                        <div class="d-flex align-items-center gap-2">
                            <span class="fw-bold text-info small text-uppercase">Weekly Trend</span>
                            <span class="text-secondary">|</span>
                            <label for="rollingWeeksInput" class="form-label mb-0 small text-secondary fw-semibold">Rolling Window:</label>
                            <input type="number" id="rollingWeeksInput" class="form-control form-control-sm bg-dark text-info border-secondary text-center fw-bold" style="width: 72px;" min="1" max="52" value="2">
                            <span class="small text-secondary">weeks</span>
                        </div>
                        <div class="text-end d-flex gap-3">
                            <span class="small text-muted">Total: <strong id="statWindowTotal" class="text-info">0 pts</strong></span>
                            <span class="small text-muted">Avg/Wk: <strong id="statWindowAvg" class="text-success">0 pts</strong></span>
                        </div>
                    </div>

                    <div id="chartContainer" class="p-2 bg-dark rounded border border-secondary text-center mb-4" style="min-height: 210px; position: relative;">
                        <svg id="velocitySvgChart" width="100%" height="200" viewBox="0 0 600 200" preserveAspectRatio="none">
                        </svg>
                    </div>

                    <!-- Bottom Chart: Daily Breakdown -->
                    <div class="d-flex justify-content-between align-items-center mb-2 bg-slate-800 p-2 rounded border border-secondary" style="background-color: #1e293b;">
                        <div class="d-flex align-items-center gap-2">
                            <span class="fw-bold text-success small text-uppercase">Daily Breakdown</span>
                            <span class="text-secondary">|</span>
                            <label for="dailyWeeksBackInput" class="form-label mb-0 small text-secondary fw-semibold">Weeks Back:</label>
                            <input type="number" id="dailyWeeksBackInput" class="form-control form-control-sm bg-dark text-success border-secondary text-center fw-bold" style="width: 65px;" min="1" max="52" value="1">
                            <span class="small text-muted" id="dailyWeekRangeLabel">(Last Week)</span>
                        </div>
                        <div class="text-end d-flex gap-3">
                            <span class="small text-muted">Week Total: <strong id="statDailyWeekTotal" class="text-success">0 pts</strong></span>
                            <span class="small text-muted">Daily Avg: <strong id="statDailyWeekAvg" class="text-info">0 pts</strong></span>
                        </div>
                    </div>

                    <div id="dailyChartContainer" class="p-2 bg-dark rounded border border-secondary text-center" style="min-height: 210px; position: relative;">
                        <svg id="dailyVelocitySvgChart" width="100%" height="200" viewBox="0 0 600 200" preserveAspectRatio="none">
                        </svg>
                    </div>
                </div>
                <div class="modal-footer border-secondary justify-content-between">
                    <span class="small text-muted">Ticks update automatically every Sunday.</span>
                    <button type="button" class="btn btn-secondary btn-sm" data-bs-dismiss="modal">Close</button>
                </div>
            </div>
        </div>
    </div>
    <datalist id="historical-obsidian-links">
        {% for link in data.get('obsidian_links', []) %}
            <option value="{{ link | safe }}"></option>
        {% endfor %}
    </datalist>
    <datalist id="historical-tags-list">
        {% for tag in data.get('all_tags', []) %}
            <option value="{{ tag }}"></option>
        {% endfor %}
    </datalist>
</body>
</html>
"""

PARTIAL_TEMPLATE = """
<script type="application/json" id="active-tags-json">{{ data.get('active_tags', []) | tojson }}</script>

<!-- Filtered Multi-Tag Chronological Agenda (Hidden by default) -->
<div id="filtered-agenda-container" class="card mb-4 border-info shadow-sm" style="display: none;">
    <div class="card-header bg-dark text-info fw-bold d-flex justify-content-between align-items-center">
        <span>🔎 Filtered Agenda: <span id="filtered-agenda-tags-label" class="text-light"></span></span>
        <span class="badge bg-info text-dark" id="filtered-agenda-count">0 Tasks</span>
    </div>
    <div class="card-body p-0">
        <ul class="list-group list-group-flush" id="filtered-agenda-list"></ul>
    </div>
</div>

<div id="default-board-sections">
    <!-- Schedule Structure Table (Today) -->
    <div class="card mb-4 shadow-sm">
        <div class="card-header fw-bold text-uppercase text-secondary fs-6 d-flex justify-content-between align-items-center">
            <span>Today's Schedule Structure <span class="badge bg-dark border border-secondary text-info ms-1">{{ data.get('today_label', '') }}</span></span>
            <div class="d-flex align-items-center gap-2">
                <span class="badge bg-success-subtle text-success border border-success-subtle rounded-pill px-3 py-2" 
                    title="Completed Fibonacci Velocity Today">
                    ⚡ Done: <strong>{{ data.get('today_fib_completed', 0) }}</strong>
                </span>
                <span class="badge bg-warning-subtle text-warning border border-warning-subtle rounded-pill px-3 py-2" 
                    title="Remaining Fibonacci Points Today">
                    🎯 Remaining: <strong>{{ data.get('today_fib_remaining', 0) }}</strong>
                </span>
                <span class="badge bg-secondary">{{ data.today|length }} Tasks Total</span>
                {% if data.today|length > 10 %}
                <button class="btn btn-sm btn-outline-secondary" type="button" data-bs-toggle="collapse" data-bs-target="#todayCollapse">
                    Toggle All
                </button>
                {% endif %}
                <!-- View Mode Toggle (List default) -->
                <div class="btn-group btn-group-sm" role="group" aria-label="Today view mode">
                    <button type="button" class="btn btn-outline-info active" id="btn-view-list" title="List view">☰ List</button>
                    <button type="button" class="btn btn-outline-info" id="btn-view-tile" title="Tile view">⊞ Tile</button>
                </div>
                <div class="input-group input-group-sm" id="tile-limit-group" style="width: 110px; display: none;" title="Max tiles shown">
                    <span class="input-group-text bg-dark border-secondary text-secondary py-0 px-1 small">Max</span>
                    <input type="number" id="tile-limit-input" class="form-control bg-dark text-info border-secondary text-center fw-bold py-0 px-1" min="1" max="50" value="10">
                </div>
                <button class="btn btn-sm btn-info text-dark fw-bold px-2" type="button" data-bs-toggle="modal" data-bs-target="#addTaskModal">
                    ＋ Task
                </button>
            </div>
        </div>
        <div class="card-body p-0">
            <div id="today-list-view">
                <div class="table-responsive">
                    <table class="table table-dark table-hover m-0 align-middle table-fixed">
                        <thead>
                            <tr class="text-secondary">
                                <th class="col-type" style="width: 12%">Type</th>
                                <th class="col-time" style="width: 10%"><span class="d-none d-md-inline">Time / Date</span><span class="d-inline d-md-none">Time</span></th>
                                <th class="col-context" style="width: 10%"><span class="d-none d-md-inline">Context</span><span class="d-inline d-md-none">Ctx</span></th>
                                <th class="col-desc" style="width: 30%">Task Description</th>
                                <th class="col-tags" style="width: 10%">Tags</th>
                                <th class="col-action action-cell text-end" style="width: 28%">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for t in data.today[:10] %}
                                <tr class="task-row {% if 'focus' in t.tags %}table-primary text-light fw-bold border-start border-4 border-info{% endif %}"
                                    data-raw="{{ t.raw|forceescape }}"
                                    data-tags="{{ t.tags|join(' ') }}"
                                    data-day-key="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                    data-display-time="{{ t.display_time|forceescape }}"
                                    data-fib="{{ t.fib_score or '0' }}"
                                    data-focused="{{ 'true' if 'focus' in t.tags else 'false' }}"
                                    style="cursor: pointer;">
                                    <td class="align-top" style="white-space: nowrap;">
                                        {% if 'focus' in t.tags %}
                                            <span class="badge bg-info text-dark fw-bold px-2 py-1">🎯 IN FOCUS</span>
                                        {% elif t.symbol == '!' %}
                                            <span class="badge badge-strong">STRONG</span>
                                        {% elif t.symbol == '?' %}
                                            <span class="badge badge-arbitrary">ARBITRARY</span>
                                        {% else %}
                                            <span class="badge badge-fluid">FLUID</span>
                                        {% endif %}
                                    </td>
                                    {% set today_iso = data.get('today_iso', '') %}
                                    {% set is_overdue = t.parsed_date and t.parsed_date.strftime('%Y-%m-%d') < today_iso %}
                                    {% set has_time = t.time and ':' in t.time %}
                                    
                                    <td class="time-badge align-top" style="white-space: nowrap;" data-time-str="{{ t.time }}">
                                        {% if is_overdue %}
                                            <span class="badge bg-danger-subtle text-danger border border-danger-subtle" title="Overdue from prior day">
                                                {{ t.parsed_date.strftime('%a %m/%d') }}{% if has_time %} {{ t.time }}{% endif %}
                                            </span>
                                        {% elif has_time %}
                                            <span class="text-info fw-semibold">{{ t.time }}</span>
                                        {% else %}
                                            <span class="text-muted small">—</span>
                                        {% endif %}
                                    </td>
                                    <td class="align-top">
                                        {% if t.contexts %}
                                            <span class="badge bg-secondary">@{{ t.contexts[0] }}</span>
                                        {% endif %}
                                        {% if t.fib_score %}
                                            <span class="badge bg-purple text-light border border-purple ms-1" style="background-color: #6b21a8;" title="Fibonacci Effort Score">⚡ {{ t.fib_score }}</span>
                                        {% endif %}
                                    </td>
                                    <td class="align-top">
                                        <div class="task-title-cell {% if t.symbol == '?' %}text-muted fst-italic{% else %}fw-semibold{% endif %}">
                                            {{ t.title | render_links | safe }}
                                        </div>
                                        {% if t.motive %}
                                            <div class="small fst-italic mt-1 ps-2 border-start border-2 border-warning {% if 'focus' in t.tags %}text-dark{% else %}text-warning-emphasis{% endif %}" style="white-space: pre-line;">
                                                💡 {{ t.motive }}
                                            </div>
                                        {% endif %}
                                        {% if t.materials %}
                                            <div class="small mt-1 ps-2 border-start border-2 border-info {% if 'focus' in t.tags %}text-dark{% else %}text-info-emphasis{% endif %}" style="white-space: pre-line;">
                                                🧰 {{ t.materials | render_links | safe }}
                                            </div>
                                        {% endif %}
                                        {% set lower_title = t.title.strip().lower() %}
                                        {% if lower_title in ['weigh in', 'add sleep score'] %}
                                            <div class="input-group input-group-sm mt-2 weigh-in-group" onclick="event.stopPropagation();" style="max-width: 240px;">
                                                <span class="input-group-text bg-dark border-info text-info">↳</span>
                                                <input type="text"
                                                    inputmode="{{ 'numeric' if lower_title == 'add sleep score' else 'decimal' }}"
                                                    class="form-control bg-dark text-light border-info weigh-in-input"
                                                    data-raw="{{ t.raw|forceescape }}"
                                                    placeholder="{{ 'add sleep score' if lower_title == 'add sleep score' else 'add weight' }}"
                                                    autocomplete="off">
                                            </div>
                                        {% endif %}
                                        {% if lower_title == 'resynch calendar' %}
                                            {% set hw = data.get('historical_weights', []) %}
                                            <div class="mt-2 p-2 rounded border border-secondary-subtle bg-dark resynch-stats-widget"
                                                onclick="event.stopPropagation();"
                                                style="max-width: 280px;">
                                                <div class="d-flex justify-content-between align-items-center mb-1 gap-2">
                                                    <span class="small fw-bold text-info text-uppercase">📊 Metrics</span>
                                                    <div class="input-group input-group-sm" style="width: 105px;">
                                                        <span class="input-group-text bg-dark border-secondary text-secondary py-0 px-1 small">Rows</span>
                                                        <input type="number"
                                                            class="form-control bg-dark text-info border-secondary text-center fw-bold py-0 px-1 resynch-rows-input"
                                                            min="1"
                                                            max="60"
                                                            value="2">
                                                    </div>
                                                </div>
                                                <table class="table table-dark table-sm table-bordered border-secondary mb-0 small resynch-stats-table">
                                                    <thead>
                                                        <tr class="text-secondary">
                                                            <th>Date</th>
                                                            <th class="text-end">Weight</th>
                                                        </tr>
                                                    </thead>
                                                    <tbody>
                                                        {% for entry in hw %}
                                                            <tr class="resynch-weight-row{% if loop.index > 2 %} d-none{% endif %}">
                                                                <td>{{ entry.date }}</td>
                                                                <td class="text-end fw-semibold text-light">{{ entry.weight }}</td>
                                                            </tr>
                                                        {% else %}
                                                            <tr>
                                                                <td colspan="2" class="text-muted fst-italic text-center">No weights logged</td>
                                                            </tr>
                                                        {% endfor %}
                                                    </tbody>
                                                </table>
                                            </div>
                                        {% endif %}
                                        {% if t.subtasks %}
                                            <ul class="list-unstyled ms-2 mt-2 mb-0 small">
                                                {% for sub in t.subtasks %}
                                                    <li class="d-flex justify-content-between align-items-center mb-1 pb-1 border-bottom border-secondary-subtle">
                                                        <span class="subtask-text-container me-3">
                                                            <span class="{% if 'focus' in t.tags %}text-dark{% else %}text-secondary{% endif %} me-1">↳</span> 
                                                            <span class="{% if 'focus' in t.tags %}text-dark{% else %}text-muted{% endif %}">{{ sub | render_links | safe }}</span>
                                                        </span>
                                                        <div class="subtask-action-container flex-shrink-0">
                                                            <button 
                                                                data-parent="{{ t.title|forceescape }}" 
                                                                data-subtask="{{ sub|forceescape }}" 
                                                                data-preserve="{{ 'true' if t.preserve_subtasks else 'false' }}"
                                                                class="btn btn-sm {% if 'focus' in t.tags %}btn-dark text-success border-success{% else %}btn-outline-success{% endif %} btn-complete-subtask py-0 px-2 fs-7"
                                                                data-bs-toggle="tooltip"
                                                                data-bs-placement="top"
                                                                title="Complete subtask">✓ Done</button>
                                                        </div>
                                                    </li>
                                                {% endfor %}
                                            </ul>
                                        {% endif %}
                                    </td>
                                    <td class="align-top">
                                        {% for tag in t.tags %}
                                            {% if tag != 'focus' and tag != 'preserve_subtasks' and not tag.startswith('fib:') %}
                                                <span class="badge bg-dark border border-secondary text-light tag-filter-pill"
                                                    data-tag="{{ tag }}"
                                                    style="cursor: pointer;"
                                                    title="Filter agenda by #{{ tag }}">#{{ tag }}</span>
                                            {% endif %}
                                        {% endfor %}
                                    </td>
                                    <td class="align-top action-cell text-end" style="white-space: nowrap;">
                                        {% if 'focus' in t.tags %}
                                        <div class="btn-group btn-group-sm mobile-action-grid">
                                            <button 
                                                data-raw="{{ t.raw|forceescape }}"
                                                data-title="{{ t.title|forceescape }}"
                                                data-motive="{{ t.motive|forceescape }}"
                                                data-materials="{{ t.materials|forceescape }}"
                                                data-symbol="{{ t.symbol }}"
                                                data-date="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                                data-time="{{ t.time or '' }}"
                                                data-tags="{{ t.tags|join(' ') }}"
                                                data-subtasks='{{ t.subtasks|tojson }}'
                                                class="btn btn-dark text-info border-info btn-edit-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Edit task">✏️</button>

                                            {% if t.time %}
                                                <a 
                                                    href="/export_ics?title={{ t.title|urlencode }}&date={{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}&time={{ t.time|urlencode if t.time else '' }}" 
                                                    class="btn btn-dark text-info border-info"
                                                    data-bs-toggle="tooltip"
                                                    data-bs-placement="top"
                                                    title="Export to Outlook/iCal">📅</a>
                                            {% endif %}

                                            {% if 'priority' not in t.tags %}
                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-secondary border-secondary btn-move-bottom"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Move task to bottom">⬇️</button>
                                            {% endif %}

                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-warning border-warning btn-shift-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Shift to tomorrow">➡️ <span class="d-none d-md-inline">Tomorrow</span></button>

                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-success border-success btn-complete-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Mark task completed"
                                                {% if t.title.strip().lower() in ['weigh in', 'add sleep score'] %}disabled{% endif %}>✓ <span class="d-none d-md-inline">Done</span></button>

                                            <button 
                                                type="button" 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-danger border-danger btn-delete-task" 
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Delete task">✕</button>
                                        </div>
                                        {% endif %}
                                    </td>
                                </tr>
                            {% endfor %}
                        </tbody>
                    </table>

                    {% if data.today|length > 10 %}
                    <div class="collapse" id="todayCollapse">
                        <table class="table table-dark table-hover m-0 align-middle table-fixed border-top border-secondary">
                            <thead>
                                <tr class="text-secondary d-none">
                                    <th class="col-type" style="width: 12%">Type</th>
                                    <th class="col-time" style="width: 10%">Time</th>
                                    <th class="col-context" style="width: 10%">Context</th>
                                    <th class="col-desc" style="width: 30%">Task Description</th>
                                    <th class="col-tags" style="width: 10%">Tags</th>
                                    <th class="col-action action-cell text-end" style="width: 28%">Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for t in data.today[10:] %}
                                <tr class="task-row {% if 'focus' in t.tags %}table-primary text-light fw-bold border-start border-4 border-info{% endif %}"
                                    data-raw="{{ t.raw|forceescape }}"
                                    data-tags="{{ t.tags|join(' ') }}"
                                    data-day-key="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                    data-display-time="{{ t.display_time|forceescape }}"
                                    data-fib="{{ t.fib_score or '0' }}"
                                    data-focused="{{ 'true' if 'focus' in t.tags else 'false' }}"
                                    style="cursor: pointer;">
                                    
                                    <td class="align-top" style="width: 12%">
                                        <div class="mobile-meta-row">
                                            {% if 'focus' in t.tags %}
                                                <span class="badge bg-info text-dark fw-bold px-2 py-1">🎯 IN FOCUS</span>
                                            {% elif t.symbol == '!' %}
                                                <span class="badge badge-strong">STRONG</span>
                                            {% elif t.symbol == '?' %}
                                                <span class="badge badge-arbitrary">ARBITRARY</span>
                                            {% else %}
                                                <span class="badge badge-fluid">FLUID</span>
                                            {% endif %}

                                            {% set today_iso = data.get('today_iso', '') %}
                                            {% set is_overdue = t.parsed_date and t.parsed_date.strftime('%Y-%m-%d') < today_iso %}
                                            {% set has_time = t.time and ':' in t.time %}

                                            <td class="time-badge align-top" style="white-space: nowrap;" data-time-str="{{ t.time }}">
                                                {% if is_overdue %}
                                                    <span class="badge bg-danger-subtle text-danger border border-danger-subtle" title="Overdue from prior day">
                                                        {{ t.parsed_date.strftime('%a %m/%d') }}{% if has_time %} {{ t.time }}{% endif %}
                                                    </span>
                                                {% elif has_time %}
                                                    <span class="text-info fw-semibold">{{ t.time }}</span>
                                                {% else %}
                                                    <span class="text-muted small">—</span>
                                                {% endif %}
                                            </td>

                                            {% if t.contexts %}
                                                <span class="badge bg-secondary ms-1 d-sm-none">@{{ t.contexts[0] }}</span>
                                            {% endif %}
                                            {% if t.fib_score %}
                                                <span class="badge bg-purple text-light border border-purple ms-1 d-sm-none" style="background-color: #6b21a8;" title="Fibonacci Effort Score">⚡ {{ t.fib_score }}</span>
                                            {% endif %}
                                        </div>
                                    </td>

                                    <td class="time-badge text-info fw-semibold align-top d-none d-sm-table-cell" style="width: 10%; white-space: nowrap;" data-time-str="{{ t.time }}">
                                        {{ t.display_time or 'Flexible' }}
                                    </td>

                                    <td class="align-top d-none d-sm-table-cell" style="width: 10%">
                                        {% if t.contexts %}
                                            <span class="badge bg-secondary">@{{ t.contexts[0] }}</span>
                                        {% endif %}
                                        {% if t.fib_score %}
                                            <span class="badge bg-purple text-light border border-purple ms-1" style="background-color: #6b21a8;" title="Fibonacci Effort Score">⚡ {{ t.fib_score }}</span>
                                        {% endif %}
                                    </td>

                                    <td class="align-top">
                                        <div class="task-title-cell {% if t.symbol == '?' %}text-muted fst-italic{% else %}fw-semibold{% endif %}">
                                            {{ t.title | render_links | safe }}
                                        </div>
                                        {% if t.motive %}
                                            <div class="small fst-italic mt-1 ps-2 border-start border-2 border-warning {% if 'focus' in t.tags %}text-dark{% else %}text-warning-emphasis{% endif %}" style="white-space: pre-line;">
                                                💡 {{ t.motive }}
                                            </div>
                                        {% endif %}
                                        {% if t.materials %}
                                            <div class="small mt-1 ps-2 border-start border-2 border-info {% if 'focus' in t.tags %}text-dark{% else %}text-info-emphasis{% endif %}" style="white-space: pre-line;">
                                                🧰 {{ t.materials | render_links | safe }}
                                            </div>
                                        {% endif %}
                                        {% set lower_title = t.title.strip().lower() %}
                                        {% if lower_title in ['weigh in', 'add sleep score'] %}
                                            <div class="input-group input-group-sm mt-2 weigh-in-group" onclick="event.stopPropagation();" style="max-width: 240px;">
                                                <span class="input-group-text bg-dark border-info text-info">↳</span>
                                                <input type="text"
                                                    inputmode="{{ 'numeric' if lower_title == 'add sleep score' else 'decimal' }}"
                                                    class="form-control bg-dark text-light border-info weigh-in-input"
                                                    data-raw="{{ t.raw|forceescape }}"
                                                    placeholder="{{ 'add sleep score' if lower_title == 'add sleep score' else 'add weight' }}"
                                                    autocomplete="off">
                                            </div>
                                        {% endif %}
                                        {% if t.subtasks %}
                                            <ul class="list-unstyled ms-1 mt-2 mb-0 small">
                                                {% for sub in t.subtasks %}
                                                    <li class="d-flex justify-content-between align-items-center mb-1 pb-1 border-bottom border-secondary-subtle gap-2">
                                                        <span class="subtask-text-container">
                                                            <span class="{% if 'focus' in t.tags %}text-dark{% else %}text-secondary{% endif %} me-1">↳</span> 
                                                            <span class="{% if 'focus' in t.tags %}text-dark{% else %}text-muted{% endif %}">{{ sub | render_links | safe }}</span>
                                                        </span>
                                                        <div class="subtask-action-container flex-shrink-0">
                                                            <button 
                                                                data-parent="{{ t.title|forceescape }}" 
                                                                data-subtask="{{ sub|forceescape }}" 
                                                                data-preserve="{{ 'true' if t.preserve_subtasks else 'false' }}"
                                                                class="btn btn-sm {% if 'focus' in t.tags %}btn-dark text-success border-success{% else %}btn-outline-success{% endif %} btn-complete-subtask py-0 px-2 fs-7"
                                                                data-bs-toggle="tooltip"
                                                                data-bs-placement="top"
                                                                title="Complete subtask">✓ Done</button>
                                                        </div>
                                                    </li>
                                                {% endfor %}
                                            </ul>
                                        {% endif %}
                                    </td>

                                    <td class="align-top" style="width: 10%">
                                        {% for tag in t.tags %}
                                            {% if tag != 'focus' and tag != 'preserve_subtasks' and not tag.startswith('fib:') %}
                                                <span class="badge bg-dark border border-secondary text-light tag-filter-pill"
                                                    data-tag="{{ tag }}"
                                                    style="cursor: pointer;"
                                                    title="Filter agenda by #{{ tag }}">#{{ tag }}</span>
                                            {% endif %}
                                        {% endfor %}
                                    </td>

                                    <td class="align-top action-cell text-end" style="width: 28%">
                                        {% if 'focus' in t.tags %}
                                        <div class="btn-group btn-group-sm mobile-action-grid">
                                            <button 
                                                data-raw="{{ t.raw|forceescape }}"
                                                data-title="{{ t.title|forceescape }}"
                                                data-motive="{{ t.motive|forceescape }}"
                                                data-materials="{{ t.materials|forceescape }}"
                                                data-symbol="{{ t.symbol }}"
                                                data-date="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                                data-time="{{ t.time or '' }}"
                                                data-tags="{{ t.tags|join(' ') }}"
                                                data-subtasks='{{ t.subtasks|tojson }}'
                                                class="btn btn-dark text-info border-info btn-edit-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Edit task">✏️</button>

                                            {% if t.time %}
                                                <a 
                                                    href="/export_ics?title={{ t.title|urlencode }}&date={{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}&time={{ t.time|urlencode if t.time else '' }}" 
                                                    class="btn btn-dark text-info border-info"
                                                    data-bs-toggle="tooltip"
                                                    data-bs-placement="top"
                                                    title="Export to Outlook/iCal">📅</a>
                                            {% endif %}

                                            {% if 'priority' not in t.tags %}
                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-secondary border-secondary btn-move-bottom"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Move task to bottom">⬇️</button>
                                            {% endif %}

                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-warning border-warning btn-shift-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Shift to tomorrow">➡️ <span class="d-none d-lg-inline">Tomorrow</span></button>

                                            <button 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-success border-success btn-complete-task"
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Mark task completed"
                                                {% if t.title.strip().lower() in ['weigh in', 'add sleep score'] %}disabled{% endif %}>✓ <span class="d-none d-md-inline">Done</span></button>

                                            <button 
                                                type="button" 
                                                data-raw="{{ t.raw|forceescape }}" 
                                                class="btn btn-dark text-danger border-danger btn-delete-task" 
                                                data-bs-toggle="tooltip"
                                                data-bs-placement="top"
                                                title="Delete task">✕</button>
                                        </div>
                                        {% endif %}
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                    {% endif %}

                    {% if not data.today %}
                    <table class="table table-dark m-0">
                        <tbody>
                            <tr>
                                <td colspan="6" class="text-center text-muted py-3 fst-italic">No active tasks scheduled for today!</td>
                            </tr>
                        </tbody>
                    </table>
                    {% endif %}
                </div>
            </div>
            <div id="today-tile-view" style="display: none;">
                <div class="today-tile-grid" id="today-tile-grid"></div>
            </div>
        </div>
    </div>

    <!-- Future Scheduled Tasks -->
    {% if data.future %}
    <div class="card mb-4 border-info shadow-sm">
        <div class="card-header bg-dark text-info fw-bold d-flex justify-content-between align-items-center">
            <span>📅 Future Scheduled Tasks ({{ data.future|length }} Total)</span>
            {% if data.future|length > 3 %}
            <button class="btn btn-sm btn-outline-info" type="button" data-bs-toggle="collapse" data-bs-target="#futureCollapse">
                Toggle All {{ data.future|length }} Items
            </button>
            {% endif %}
        </div>
        <div class="card-body p-0">
            <ul class="list-group list-group-flush border-bottom border-secondary">
                {% for t in data.future[:3] %}
                    <li class="list-group-item {% if t.is_first_of_day %}border-start border-4 border-info text-light{% else %}bg-transparent text-light{% endif %} border-secondary d-flex justify-content-between align-items-center gap-3"
                        data-raw="{{ t.raw|forceescape }}"
                        data-tags="{{ t.tags|join(' ') }}"
                        data-day-key="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else '' }}"
                        data-display-time="{{ t.display_time|forceescape }}"
                        data-fib="{{ t.fib_score or '0' }}"
                        {% if t.is_first_of_day %}style="background-color: rgba(13, 202, 240, 0.08);"{% endif %}>
                        <div class="text-truncate flex-grow-1 min-w-0">
                            <span class="badge bg-info text-dark me-2">{{ t.display_time }}</span>
                            {% if t.is_first_of_day %}
                                <span class="badge text-light border border-info-subtle me-2" style="background-color: #6b21a8;" title="Total Fibonacci scheduled for this day">⚡ Day Total: {{ t.day_total_fib }}</span>
                            {% endif %}
                            <span class="future-task-title fw-semibold {% if t.is_first_of_day %}text-info{% endif %}">{{ t.title | render_links | safe }}</span>
                            {% if t.contexts %}<span class="badge bg-secondary ms-2">@{{ t.contexts[0] }}</span>{% endif %}
                            {% for tag in t.tags %}
                                {% if tag != 'focus' and tag != 'preserve_subtasks' and not tag.startswith('fib:') %}
                                    <span class="badge bg-dark border border-secondary text-light tag-filter-pill"
                                        data-tag="{{ tag }}"
                                        style="cursor: pointer;"
                                        title="Filter agenda by #{{ tag }}">#{{ tag }}</span>
                                {% endif %}
                            {% endfor %}
                        </div>
                        <div class="btn-group btn-group-sm flex-shrink-0">
                            <button 
                                data-raw="{{ t.raw|forceescape }}"
                                data-title="{{ t.title|forceescape }}"
                                data-motive="{{ t.motive|forceescape }}"
                                data-materials="{{ t.materials|forceescape }}"
                                data-symbol="{{ t.symbol }}"
                                data-date="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                data-time="{{ t.time or '' }}"
                                data-tags="{{ t.tags|join(' ') }}"
                                data-subtasks='{{ t.subtasks|tojson }}'
                                class="btn btn-dark text-info border-info btn-edit-task"
                                data-bs-toggle="tooltip"
                                data-bs-placement="top"
                                title="Edit task">✏️</button>
                                <a href="/export_ics?raw={{ t.raw|urlencode }}"
                                    class="btn btn-sm btn-outline-info ms-1 btn-export-ics"
                                    title="Download .ics calendar file"
                                    onclick="event.stopPropagation();">📅</a>
                            <button 
                                data-raw="{{ t.raw|forceescape }}" 
                                class="btn btn-outline-info btn-make-today">📌 Today</button>
                        </div>
                    </li>
                {% endfor %}
            </ul>
            
            {% if data.future|length > 3 %}
            <div class="collapse" id="futureCollapse">
                <ul class="list-group list-group-flush">
                    {% for t in data.future[3:] %}
                        <li class="list-group-item {% if t.is_first_of_day %}border-start border-4 border-info text-light{% else %}bg-transparent text-muted{% endif %} border-secondary d-flex justify-content-between align-items-center gap-3"
                            data-raw="{{ t.raw|forceescape }}"
                            data-tags="{{ t.tags|join(' ') }}"
                            data-day-key="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else '' }}"
                            data-display-time="{{ t.display_time|forceescape }}"
                            data-fib="{{ t.fib_score or '0' }}"
                            {% if t.is_first_of_day %}style="background-color: rgba(13, 202, 240, 0.08);"{% endif %}>
                            <div class="text-truncate flex-grow-1 min-w-0">
                                <span class="badge {% if t.is_first_of_day %}bg-info text-dark{% else %}bg-secondary{% endif %} me-2">{{ t.display_time }}</span>
                                {% if t.is_first_of_day %}
                                    <span class="badge text-light border border-info-subtle me-2" style="background-color: #6b21a8;" title="Total Fibonacci scheduled for this day">⚡ Day Total: {{ t.day_total_fib }}</span>
                                {% endif %}
                                <span class="future-task-title {% if t.is_first_of_day %}fw-semibold text-info{% endif %}">{{ t.title | render_links | safe }}</span>
                                {% if t.contexts %}<span class="badge bg-secondary ms-2">@{{ t.contexts[0] }}</span>{% endif %}
                                {% for tag in t.tags %}
                                    {% if tag != 'focus' and tag != 'preserve_subtasks' and not tag.startswith('fib:') %}
                                        <span class="badge bg-dark border border-secondary text-light tag-filter-pill"
                                            data-tag="{{ tag }}"
                                            style="cursor: pointer;"
                                            title="Filter agenda by #{{ tag }}">#{{ tag }}</span>
                                    {% endif %}
                                {% endfor %}
                            </div>

                            <div class="btn-group btn-group-sm flex-shrink-0">
                                <button 
                                    data-raw="{{ t.raw|forceescape }}"
                                    data-title="{{ t.title|forceescape }}"
                                    data-motive="{{ t.motive|forceescape }}"
                                    data-materials="{{ t.materials|forceescape }}"
                                    data-symbol="{{ t.symbol }}"
                                    data-date="{{ t.parsed_date.strftime('%Y-%m-%d') if t.parsed_date else data.get('today_iso', '') }}"
                                    data-time="{{ t.time or '' }}"
                                    data-tags="{{ t.tags|join(' ') }}"
                                    data-subtasks='{{ t.subtasks|tojson }}'
                                    class="btn btn-dark text-info border-info btn-edit-task"
                                    data-bs-toggle="tooltip"
                                    data-bs-placement="top"
                                    title="Edit task">✏️</button>
                                    <a href="/export_ics?raw={{ t.raw|urlencode }}"
                                        class="btn btn-sm btn-outline-info ms-1 btn-export-ics"
                                        title="Download .ics calendar file"
                                        onclick="event.stopPropagation();">📅</a>
                                <button 
                                    data-raw="{{ t.raw|forceescape }}" 
                                    class="btn btn-outline-info btn-make-today">📌 Today</button>
                            </div>
                        </li>
                    {% endfor %}
                </ul>
            </div>
            {% endif %}
        </div>
    </div>
    {% endif %}

    <div class="row g-4 mb-4">
        <!-- Low-Hanging Fruit (<15m / Low Energy) -->
        <div class="col-md-6">
            <div class="card h-100 border-success shadow-sm">
                <div class="card-header bg-success text-white fw-bold">
                    ⚡ Low-Hanging Fruit (&lt;15m / Low Energy)
                </div>
                <ul class="list-group list-group-flush">
                    {% set quick_count = namespace(value=0) %}
                    {% for t in data.today %}
                        {% if 'quick' in t.tags or 'low_energy' in t.tags or t.fib_score == '0' %}
                            {% set quick_count.value = quick_count.value + 1 %}
                            <li class="list-group-item bg-transparent text-light border-secondary d-flex justify-content-between align-items-center gap-2">
                                <span class="text-break">{{ t.title | render_links | safe }}</span>
                                <button data-raw="{{ t.raw|forceescape }}" class="btn btn-outline-success btn-complete btn-complete-task flex-shrink-0">✓</button>
                            </li>
                        {% endif %}
                    {% endfor %}
                    {% if quick_count.value == 0 %}
                        <li class="list-group-item bg-transparent text-muted fst-italic border-secondary">None logged</li>
                    {% endif %}
                </ul>
            </div>
        </div>

        <!-- Gap Fillers (While Waiting on Main Task) -->
        <div class="col-md-6">
            <div class="card h-100 border-warning shadow-sm">
                <div class="card-header bg-warning text-dark fw-bold">
                    ⏳ Gap Fillers (While Waiting on Main Task)
                </div>
                <ul class="list-group list-group-flush">
                    {% set wait_count = namespace(value=0) %}
                    {% for t in data.today %}
                        {% set has_wait = false %}
                        {% for tag in t.tags %}
                            {% if tag == 'wait' or tag.startswith('wait:') %}
                                {% set has_wait = true %}
                            {% endif %}
                        {% endfor %}
                        
                        {% if has_wait %}
                            {% set wait_count.value = wait_count.value + 1 %}
                            <li class="list-group-item bg-transparent text-light border-secondary d-flex justify-content-between align-items-center gap-2">
                                <span class="text-break">{{ t.title | render_links | safe }}</span>
                                <div class="flex-shrink-0">
                                    {% for tag in t.tags %}
                                        {% if tag == 'wait' or tag.startswith('wait:') %}
                                            <span class="badge bg-secondary me-2">#{{ tag }}</span>
                                        {% endif %}
                                    {% endfor %}
                                    <button data-raw="{{ t.raw|forceescape }}" class="btn btn-outline-success btn-complete btn-complete-task">✓</button>
                                </div>
                            </li>
                        {% endif %}
                    {% endfor %}
                    {% if wait_count.value == 0 %}
                        <li class="list-group-item bg-transparent text-muted fst-italic border-secondary">None logged</li>
                    {% endif %}
                </ul>
            </div>
        </div>
    </div>

    {% if data.completed %}
    <div class="card border-secondary">
        <div class="card-header bg-dark text-muted d-flex justify-content-between align-items-center">
            <span>📅 Completed History ({{ data.completed|length }} Total)</span>
            <button class="btn btn-sm btn-outline-secondary" type="button" data-bs-toggle="collapse" data-bs-target="#completedCollapse">
                Toggle Archive
            </button>
        </div>
        <div class="collapse show" id="completedCollapse">
            <div class="accordion accordion-flush" id="completedMonthsAccordion">
                {% for month in data.get('completed_calendar', []) %}
                    <div class="accordion-item bg-transparent border-secondary">
                        <h2 class="accordion-header" id="heading-{{ month.month_key }}">
                            <button class="accordion-button collapsed bg-dark text-light py-2 px-3 shadow-none"
                                    type="button"
                                    data-bs-toggle="collapse"
                                    data-bs-target="#collapse-{{ month.month_key }}"
                                    aria-expanded="false"
                                    aria-controls="collapse-{{ month.month_key }}">
                                <span class="fw-semibold text-info me-2">{{ month.short_label }}</span>
                                <span class="badge bg-secondary rounded-pill">{{ month.count }}</span>
                                <span class="ms-auto small text-muted me-2">{{ month.label }}</span>
                            </button>
                        </h2>
                        <div id="collapse-{{ month.month_key }}"
                            class="accordion-collapse collapse"
                            aria-labelledby="heading-{{ month.month_key }}">
                            <div class="accordion-body p-0">
                                {% for day in month.days %}
                                    <div class="border-top border-secondary px-3 py-2">
                                        <div class="d-flex justify-content-between align-items-center mb-1">
                                            <span class="small fw-bold text-secondary text-uppercase">{{ day.label }}</span>
                                            <span class="badge bg-dark border border-secondary text-muted">{{ day.tasks|length }}</span>
                                        </div>
                                        <ul class="list-unstyled mb-0 ms-2">
                                            {% for item in day.tasks %}
                                                <li class="d-flex justify-content-between align-items-center text-muted small py-1 border-bottom border-secondary-subtle gap-2">
                                                    <span class="text-decoration-line-through text-break">✓ {{ item | render_links | safe }}</span>
                                                    <button
                                                        type="button"
                                                        data-item="{{ item|forceescape }}"
                                                        class="btn btn-sm btn-outline-warning py-0 px-2 btn-uncomplete-task flex-shrink-0"
                                                        data-bs-toggle="tooltip"
                                                        data-bs-placement="top"
                                                        title="Return to active tasks">↩️</button>
                                                </li>
                                            {% endfor %}
                                        </ul>
                                    </div>
                                {% endfor %}
                            </div>
                        </div>
                    </div>
                {% endfor %}
            </div>
        </div>
    </div>
    {% endif %}
</div>
"""

# Helpers

def insert_date_at_front(raw_line: str, date_str: str) -> str:
    stripped = raw_line.strip()
    if stripped and stripped[0] in "!*?":
        symbol = stripped[0]
        content = stripped[1:].strip()
        return f"{symbol} {date_str} {content}"
    return f"{date_str} {stripped}"

def render_links(text: str) -> str:
    if not text:
        return ""

    text = html.unescape(text)

    pattern_std = r'\[([^\]]+)\]\((obsidian://[^\s)]+|https?://[^\s)]+)\)'
    text = re.sub(
        pattern_std, 
        r'<a href="\2" target="_blank" class="text-info text-decoration-underline" onclick="event.stopPropagation();">\1</a>', 
        text
    )

    pattern_alt = r'\((obsidian://[^\s)]+|https?://[^\s)]+)\)\[([^\]]+)\]'
    text = re.sub(
        pattern_alt, 
        r'<a href="\1" target="_blank" class="text-info text-decoration-underline" onclick="event.stopPropagation();">\1</a>', 
        text
    )

    return text

app.jinja_env.filters['render_links'] = render_links

def get_historical_weights(file_path: str) -> list:
    """
    Scans # Done in tasks.txt for completed 'Weigh in' entries and returns
    a list of dicts sorted newest-first: [{"date": "12/31", "weight": "194.3"}, ...]
    """
    path = Path(file_path)
    if not path.exists():
        return []

    lines = path.read_text().splitlines()
    in_done = False
    now = datetime.now()
    entries = []

    current_date_obj = None
    current_date_str = None
    in_weigh_in_parent = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done = True
            continue
        elif stripped.startswith("#") and in_done:
            in_done = False
            continue

        if not in_done or not stripped:
            continue

        # 1. FIRST: check if this line is a weight belonging to the previous "Weigh in" line
        if in_weigh_in_parent:
            w_match = re.match(
                r'^(?:x\s*|✓\s*|[-*]\s*)*(\d{2,3}(?:\.\d+)?)\s*(?:lbs?|lb)?$',
                stripped,
                re.IGNORECASE,
            )
            if w_match and current_date_obj:
                entries.append({
                    "date": current_date_str,
                    "weight": w_match.group(1),
                    "sort_key": current_date_obj,
                })
                in_weigh_in_parent = False
                continue

        # 2. Otherwise, parse it as a top-level done entry
        in_weigh_in_parent = "weigh in" in stripped.lower()
        date_match = re.search(r'(?<!\d:)\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b(?!\:\d{2})', stripped)
        if date_match:
            m, d = int(date_match.group(1)), int(date_match.group(2))
            y_raw = date_match.group(3)
            if y_raw:
                y = int(y_raw)
                y = 2000 + y if y < 100 else y
            else:
                y = now.year if m <= now.month else now.year - 1
            try:
                current_date_obj = datetime(y, m, d).date()
            except ValueError:
                current_date_obj = now.date()
            current_date_str = f"{m}/{d}/{str(y)[-2:]}" if y != now.year else f"{m}/{d}"
        else:
            current_date_obj = now.date()
            current_date_str = f"{now.month}/{now.day}"

        # 3. Handle single-line entries like "x 12/31 Weigh in 194.3"
        if in_weigh_in_parent:
            inline_w = re.search(r'weigh in\s+(\d{2,3}(?:\.\d+)?)', stripped, re.IGNORECASE)
            if inline_w:
                entries.append({
                    "date": current_date_str,
                    "weight": inline_w.group(1),
                    "sort_key": current_date_obj,
                })
                in_weigh_in_parent = False

    entries.sort(key=lambda e: e["sort_key"], reverse=True)
    return [{"date": e["date"], "weight": e["weight"]} for e in entries]

def sort_tasks(tasks: list) -> list:
    """
    Sorts tasks by:
    1. Priority status (is_priority = True first)
    2. Ascending ord_score (#ord:10 < #ord:20 < float('inf'))
    3. Preserved original file appearance order
    """
    return sorted(
        tasks,
        key=lambda t: (
            not (t.get("symbol") == "!" or "priority" in t.get("tags", [])),
            t.get("ord_score", float("inf"))
        )
    )

# Endpoints

@app.route("/")
def index():
    data = parse_tasks(str(TASK_FILE))
    social_stats = get_monthly_social_stats(str(TASK_FILE))
    now = datetime.now()
    data["today_iso"] = now.strftime("%Y-%m-%d")
    data["today_label"] = now.strftime("%a %m/%d")
    data["historical_weights"] = get_historical_weights(str(TASK_FILE))
    return render_template_string(
        HTML_TEMPLATE.replace("{% include 'board_partial.html' %}", PARTIAL_TEMPLATE), 
        data=data,
        social_stats=social_stats,
    )

@app.route("/partial")
def partial():
    data = parse_tasks(str(TASK_FILE))
    now = datetime.now()
    data["today_iso"] = now.strftime("%Y-%m-%d")
    data["today_label"] = now.strftime("%a %m/%d")
    data["historical_weights"] = get_historical_weights(str(TASK_FILE))
    return render_template_string(PARTIAL_TEMPLATE, data=data)

@app.route("/add_task", methods=["POST"])
def add_task():
    req_data = request.get_json() or {}
    symbol = req_data.get("symbol", "*")
    description = req_data.get("description", "").strip()
    tags = req_data.get("tags", [])
    subtasks = req_data.get("subtasks", [])
    selected_date_str = req_data.get("date")

    if not description or not TASK_FILE.exists():
        return jsonify({"status": "error", "message": "Description required"}), 400

    if selected_date_str:
        try:
            target_dt = datetime.strptime(selected_date_str, "%Y-%m-%d")
        except ValueError:
            target_dt = datetime.now()
    else:
        target_dt = datetime.now()

    now = datetime.now()
    if target_dt.year != now.year:
        date_shorthand = f"{target_dt.month}/{target_dt.day}/{target_dt.strftime('%y')}"
    else:
        date_shorthand = f"{target_dt.month}/{target_dt.day}"

    time_str = (req_data.get("time") or "").strip()

    formatted_tags = " ".join([f"#{t.strip('#')}" for t in tags if t.strip()])
    line_parts = [symbol, date_shorthand]
    if time_str:
        line_parts.append(time_str)
    line_parts.append(description)
    parent_line = " ".join(line_parts)
    if formatted_tags:
        parent_line += f" {formatted_tags}"

    motive = (req_data.get("motive") or "").strip()
    materials = (req_data.get("materials") or "").strip()

    task_block = [parent_line]
    for m_line in motive.splitlines():
        if m_line.strip():
            task_block.append(f"  > {m_line.strip()}")
    for mat_line in materials.splitlines():
        if mat_line.strip():
            task_block.append(f"  + {mat_line.strip()}")
    for sub in subtasks:
        sub_clean = sub.strip()
        if sub_clean:
            task_block.append(f"  * {sub_clean}")
            
    lines = TASK_FILE.read_text().splitlines()
    new_lines = []
    inserted = False

    for line in lines:
        if line.strip() == "# Done" and not inserted:
            new_lines.extend(task_block)
            new_lines.append("")
            inserted = True
        new_lines.append(line)

    if not inserted:
        new_lines.extend(task_block)

    new_lines = normalize_task_lines(new_lines)
    TASK_FILE.write_text("\n".join(new_lines) + "\n")
    return jsonify({"status": "ok"})

@app.route("/api/fib_velocity", methods=["GET"])
def get_fib_velocity():
    if not TASK_FILE.exists():
        return jsonify({
            "weeks": [],
            "points": [],
            "daily_points": [],
            "monthly_steps": [],
            "monthly_water": [],
            "monthly_social": []
        })
    
    content = TASK_FILE.read_text()
    lines = content.splitlines()

    completed_fib_items = []
    all_completed_dates = []
    step_dates_by_month = {}
    water_dates_by_month = {}
    in_done_section = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done_section = True
            continue
        elif stripped.startswith("#") and in_done_section:
            in_done_section = False

        if in_done_section or stripped.startswith("x ") or stripped.startswith("✓ "):
            date_match = re.search(r'(?<!\d:)\b(\d{1,2})/(\d{1,2})\b(?!\:\d{2})', stripped)
            if date_match:
                month, day = int(date_match.group(1)), int(date_match.group(2))
                now = datetime.now()
                year = now.year if month <= now.month else now.year - 1
                try:
                    item_date = datetime(year, month, day).date()
                except ValueError:
                    item_date = now.date()
                all_completed_dates.append(item_date)
            else:
                item_date = datetime.now().date()
                all_completed_dates.append(item_date)

            fib_match = re.search(r'#fib:(\d+(?:\.\d+)?)', stripped, re.IGNORECASE)
            if fib_match:
                points = float(fib_match.group(1))
                completed_fib_items.append((item_date, points))

            if re.search(r'(?:#steps\b|\bsteps\b)', stripped, re.IGNORECASE):
                ym_key = (item_date.year, item_date.month)
                step_dates_by_month.setdefault(ym_key, set()).add(item_date)

            if 'drink water' in stripped.lower():
                ym_key = (item_date.year, item_date.month)
                water_dates_by_month.setdefault(ym_key, set()).add(item_date)

    now = datetime.now()
    current_month_key = f"{now.year}-{now.month:02d}"
    raw_social = get_monthly_social_stats(str(TASK_FILE))
    monthly_social = [
        {
            "month": m["month_key"],
            "label": datetime.strptime(m["month_key"], "%Y-%m").strftime("%b %Y"),
            "yes_days": m["social_days"],
            "total_days": m["total_days"],
            "percentage": m["percentage"],
        }
        for m in sorted(raw_social.get("months", []), key=lambda x: x["month_key"])
        if m["month_key"] < current_month_key
    ]
    current_ym = (now.year, now.month)
    monthly_steps = []
    for (yr, mo) in sorted(step_dates_by_month.keys()):
        if (yr, mo) >= current_ym:
            continue
        days_in_month = calendar.monthrange(yr, mo)[1]
        yes_days = len(step_dates_by_month[(yr, mo)])
        pct = round((yes_days / days_in_month) * 100, 1)
        monthly_steps.append({
            "month": f"{yr}-{mo:02d}",
            "label": datetime(yr, mo, 1).strftime("%b %Y"),
            "yes_days": yes_days,
            "total_days": days_in_month,
            "percentage": pct
        })
    monthly_water = []
    for (yr, mo) in sorted(water_dates_by_month.keys()):
        if (yr, mo) >= current_ym:
            continue
        days_in_month = calendar.monthrange(yr, mo)[1]
        yes_days = len(water_dates_by_month[(yr, mo)])
        pct = round((yes_days / days_in_month) * 100, 1)
        monthly_water.append({
            "month": f"{yr}-{mo:02d}",
            "label": datetime(yr, mo, 1).strftime("%b %Y"),
            "yes_days": yes_days,
            "total_days": days_in_month,
            "percentage": pct
        })

    if not all_completed_dates:
        return jsonify({
            "weeks": [],
            "points": [],
            "daily_points": [],
            "monthly_steps": monthly_steps,
            "monthly_water": monthly_water,
            "monthly_social": monthly_social
        })
    
    today = datetime.now().date()
    days_since_sunday = (today.weekday() + 1) % 7
    last_closed_sunday = today - timedelta(days=days_since_sunday)
    if days_since_sunday == 0:
        last_closed_sunday = today

    earliest_date = min(all_completed_dates)
    days_to_sun = (6 - earliest_date.weekday()) % 7
    first_sunday = earliest_date + timedelta(days=days_to_sun)

    weekly_totals = {}
    weekly_daily_breakdown = {}
    curr_sunday = first_sunday
    while curr_sunday <= last_closed_sunday:
        weekly_totals[curr_sunday] = 0
        weekly_daily_breakdown[curr_sunday] = [0] * 7
        curr_sunday += timedelta(weeks=1)

    for item_date, points in completed_fib_items:
        days_to_sun = (6 - item_date.weekday()) % 7
        target_sunday = item_date + timedelta(days=days_to_sun)
        if target_sunday in weekly_totals:
            weekly_totals[target_sunday] += points
            weekly_daily_breakdown[target_sunday][item_date.weekday()] += points

    sorted_weeks = sorted(weekly_totals.keys())
    labels = [w.strftime("%m/%d") for w in sorted_weeks]
    values = [
        int(weekly_totals[w]) if float(weekly_totals[w]).is_integer() else round(weekly_totals[w], 1)
        for w in sorted_weeks
    ]
    daily_values = [
        [int(d) if float(d).is_integer() else round(d, 1) for d in weekly_daily_breakdown[w]]
        for w in sorted_weeks
    ]

    return jsonify({
        "weeks": labels,
        "points": values,
        "daily_points": daily_values,
        "monthly_steps": monthly_steps,
        "monthly_water": monthly_water,
        "monthly_social": monthly_social
    })

@app.route("/bad_weather_shift", methods=["POST"])
def bad_weather_shift():
    if not TASK_FILE.exists():
        return jsonify({"moved": [], "count": 0})

    data = parse_tasks(str(TASK_FILE))
    today_sunny = [
        t for t in data.get("today", [])
        if "sunny-day" in [tag.lower() for tag in t.get("tags", [])]
    ]

    if not today_sunny:
        return jsonify({"moved": [], "count": 0, "message": "No #sunny-day tasks scheduled for today."})

    moved = []
    for task in today_sunny:
        raw_line = task["raw"]
        result = shift_task_with_fib_capacity(str(TASK_FILE), raw_line)
        updated_line = result["updated_line"]

        lines = TASK_FILE.read_text().splitlines()
        new_lines = []
        replaced = False
        for line in lines:
            if not replaced and line.strip() == raw_line.strip():
                new_lines.append(updated_line)
                replaced = True
            else:
                new_lines.append(line)

        if replaced:
            new_lines = normalize_task_lines(new_lines)
            TASK_FILE.write_text("\n".join(new_lines) + "\n")
            moved.append({
                "title": task["title"],
                "target_date": result["target_date"],
                "days_moved": result["days_moved"],
                "message": result["message"],
            })

    return jsonify({
        "moved": moved,
        "count": len(moved),
        "message": f"Shifted {len(moved)} #sunny-day task(s) due to bad weather."
    })

@app.route("/complete_task", methods=["POST"])
def complete_task():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")
    subtask_entry = (req_data.get("subtask_entry") or "").strip()

    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error", "message": "Missing raw_line or task file"}), 400

    raw_tags = re.findall(r'#([\w-]+(?::[\w-]+)?)', raw_line)
    tags = [t.lower() for t in raw_tags]
    preserve_subtasks = ("preserve_subtasks" in tags) or ("keep_subtasks" in tags) or bool(subtask_entry)

    etl_complete_task(
        str(TASK_FILE),
        raw_line,
        preserve_subtasks=preserve_subtasks,
        extra_subtask=subtask_entry or None,
    )

    step_update = None
    if "weigh in" in raw_line.lower() and subtask_entry:
        try:
            today_weight = float(subtask_entry)
            step_update = update_step_goal_from_weight(str(TASK_FILE), today_weight)
        except ValueError:
            pass

    return jsonify({"status": "ok", "step_update": step_update})

@app.route("/complete_subtask", methods=["POST"])
def complete_subtask():
    req_data = request.get_json() or {}
    parent_title = req_data.get("parent_title")
    subtask_text = req_data.get("subtask")
    preserve_subtasks = req_data.get("preserve_subtasks", True)
    
    if not parent_title or not subtask_text or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400

    target_parent = html.unescape(parent_title).strip().lower()
    raw_subtask = html.unescape(subtask_text).strip().lower()
    clean_subtask = re.sub(r'<[^>]+>', '', raw_subtask).strip()

    lines = TASK_FILE.read_text().splitlines()
    new_lines = []
    in_target_parent = False
    completed_subtask_entry = None

    for line in lines:
        if in_target_parent and (line.startswith(" ") or line.startswith("\t")):
            stripped_sub = line.strip()
            clean_line_sub = re.sub(r'^\*\s*', '', stripped_sub).lower()
            plain_file_sub = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', clean_line_sub)

            if (raw_subtask == clean_line_sub) or \
               (raw_subtask in clean_line_sub) or \
               (clean_subtask in clean_line_sub) or \
               (clean_subtask in plain_file_sub) or \
               (plain_file_sub in raw_subtask):
                completed_subtask_entry = f"✓ {stripped_sub.lstrip('* ')}"
                continue

            new_lines.append(line)
            continue

        stripped = line.strip()

        if stripped and stripped[0] in "!*?":
            clean_parent_line = re.sub(r'^[!*?]\s*', '', stripped)
            clean_parent_line = re.sub(r'^\d{1,2}/\d{1,2}\s*', '', clean_parent_line)
            clean_parent_line = re.sub(r'\s+[@#]\S+', '', clean_parent_line).strip().lower()

            if (target_parent in clean_parent_line) or \
               (clean_parent_line in target_parent) or \
               all(word in clean_parent_line for word in target_parent.split()):
                in_target_parent = True
            else:
                in_target_parent = False

            new_lines.append(line)
            continue

        if stripped and stripped.startswith("#"):
            in_target_parent = False

        new_lines.append(line)

    if preserve_subtasks and completed_subtask_entry:
        if "# Done" not in new_lines:
            new_lines.append("\n# Done")
        new_lines.append(completed_subtask_entry)

    lines = normalize_task_lines(lines)
    new_lines = normalize_task_lines(new_lines)
    TASK_FILE.write_text("\n".join(new_lines) + "\n")
    return jsonify({"status": "ok"})

@app.route("/delete_task", methods=["POST"])
def delete_task():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")
    
    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400
    delete_line(str(TASK_FILE), raw_line)
    return jsonify({"status": "ok"})

@app.route("/edit_task", methods=["POST"])
def edit_task():
    req_data = request.get_json() or {}
    old_raw = req_data.get("old_raw") or req_data.get("old_raw_line")
    symbol = req_data.get("symbol", "*")
    description = req_data.get("description", "").strip()
    tags = req_data.get("tags", [])
    subtasks = req_data.get("subtasks", [])
    selected_date_str = req_data.get("date")

    if not old_raw or not description or not TASK_FILE.exists():
        return jsonify({"status": "error", "message": "Missing required fields"}), 400

    if selected_date_str:
        try:
            target_dt = datetime.strptime(selected_date_str, "%Y-%m-%d")
        except ValueError:
            target_dt = datetime.now()
    else:
        target_dt = datetime.now()

    now = datetime.now()
    if target_dt.year != now.year:
        date_shorthand = f"{target_dt.month}/{target_dt.day}/{target_dt.strftime('%y')}"
    else:
        date_shorthand = f"{target_dt.month}/{target_dt.day}"

    time_str = (req_data.get("time") or "").strip()

    formatted_tags = " ".join([f"#{t.strip('#')}" for t in tags if t.strip()])
    line_parts = [symbol, date_shorthand]
    if time_str:
        line_parts.append(time_str)
    line_parts.append(description)
    new_parent_line = " ".join(line_parts)
    if formatted_tags:
        new_parent_line += f" {formatted_tags}"

    motive = (req_data.get("motive") or "").strip()
    materials = (req_data.get("materials") or "").strip()

    new_block = [new_parent_line]
    for m_line in motive.splitlines():
        if m_line.strip():
            new_block.append(f"  > {m_line.strip()}")
    for mat_line in materials.splitlines():
        if mat_line.strip():
            new_block.append(f"  + {mat_line.strip()}")
    for sub in subtasks:
        sub_clean = sub.strip()
        if sub_clean:
            new_block.append(f"  * {sub_clean}")

    lines = TASK_FILE.read_text().splitlines()
    new_lines = []
    replacing = False
    target_clean = html.unescape(old_raw).strip()

    matched = False
    for line in lines:
        if not matched and line.strip().lower() == target_clean.lower():
            replacing = True
            matched = True
            new_lines.extend(new_block)
            continue

        if replacing:
            if line.startswith(" ") or line.startswith("\t"):
                continue
            else:
                replacing = False

        new_lines.append(line)
    new_lines = normalize_task_lines(new_lines)
    TASK_FILE.write_text("\n".join(new_lines) + "\n")
    return jsonify({"status": "ok"})

@app.route("/export_ics")
def export_ics():
    raw_line = request.args.get("raw", "").strip()
    if not raw_line:
        return "Missing task data", 400

    # Parse date (supports M/D and M/D/YY(YY))
    dt = parse_date(raw_line)
    if not dt:
        dt = datetime.now()

    # Check for time or time range (e.g., 14:00 or 14:00-15:30)
    time_match = re.search(r'\b(\d{1,2}):(\d{2})(?:\s*-\s*(\d{1,2}):(\d{2}))?\b', raw_line)
    if time_match:
        start_h, start_m = int(time_match.group(1)), int(time_match.group(2))
        dtstart = dt.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        if time_match.group(3) and time_match.group(4):
            end_h, end_m = int(time_match.group(3)), int(time_match.group(4))
            dtend = dt.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
        else:
            dtend = dtstart + timedelta(hours=1)
        dtstart_line = f"DTSTART:{dtstart.strftime('%Y%m%dT%H%M%S')}"
        dtend_line = f"DTEND:{dtend.strftime('%Y%m%dT%H%M%S')}"
    else:
        # All-day event for date-only future tasks
        next_day = dt + timedelta(days=1)
        dtstart_line = f"DTSTART;VALUE=DATE:{dt.strftime('%Y%m%d')}"
        dtend_line = f"DTEND;VALUE=DATE:{next_day.strftime('%Y%m%d')}"

    # Clean title (strip symbol, date/time, @contexts, #tags)
    title = re.sub(r'^[!*?]\s*', '', raw_line)
    title = re.sub(r'\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b', '', title)
    title = re.sub(r'\b\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?\b', '', title)
    title = re.sub(r'[@#][\w:-]+', '', title)
    title = re.sub(r'\s+', ' ', title).strip() or "Scheduled Task"

    # Escape commas/semicolons/newlines for RFC 5545
    def ics_escape(val: str) -> str:
        return val.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")

    ics_content = "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Low Friction Dashboard//Task Export//EN",
        "BEGIN:VEVENT",
        f"UID:{uuid.uuid4()}@low-friction-dashboard",
        f"DTSTAMP:{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
        dtstart_line,
        dtend_line,
        f"SUMMARY:{ics_escape(title)}",
        "END:VEVENT",
        "END:VCALENDAR",
        ""
    ])

    slug = re.sub(r'[^a-zA-Z0-9_-]+', '_', title.lower()).strip('_') or "task"
    return Response(
        ics_content,
        mimetype="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{slug}.ics"'}
    )

@app.route("/make_today", methods=["POST"])
def make_today():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")

    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400

    lines = TASK_FILE.read_text().splitlines()
    new_lines = []

    for line in lines:
        if line.strip() == raw_line.strip():
            new_lines.append(make_line_today(line))
        else:
            new_lines.append(line)

    new_lines = normalize_task_lines(new_lines)
    TASK_FILE.write_text("\n".join(new_lines) + "\n")
    return jsonify({"status": "ok"})

@app.route("/move_to_bottom", methods=["POST"])
def move_to_bottom():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")

    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400

    move_line_to_bottom(str(TASK_FILE), raw_line)
    return jsonify({"status": "ok"})

@app.route("/shift_task", methods=["POST"])
def shift_task():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")

    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400

    shift_result = shift_task_with_fib_capacity(str(TASK_FILE), raw_line)
    lines = TASK_FILE.read_text().splitlines()
    new_lines = []
    shifted = False

    for line in lines:
        if not shifted and line.strip() == raw_line.strip():
            new_lines.append(shift_result["updated_line"])
            shifted = True
        else:
            new_lines.append(line)

    new_lines = normalize_task_lines(new_lines)
    TASK_FILE.write_text("\n".join(new_lines) + "\n")
    return jsonify({
        "status": "ok",
        "days_moved": shift_result["days_moved"],
        "target_date": shift_result["target_date"],
        "message": shift_result["message"],
    })

@app.route("/stream")
def stream():
    def event_stream():
        last_mtime = 0
        while True:
            if TASK_FILE.exists():
                mtime = TASK_FILE.stat().st_mtime
                if mtime > last_mtime:
                    last_mtime = mtime
                    yield "data: reload\n\n"
            time.sleep(0.5)

    return Response(event_stream(), mimetype="text/event-stream")

@app.route("/toggle_focus", methods=["POST"])
def toggle_focus():
    req_data = request.get_json() or {}
    raw_line = req_data.get("raw_line")

    if not raw_line or not TASK_FILE.exists():
        return jsonify({"status": "error"}), 400

    toggle_line_focus(str(TASK_FILE), raw_line)
    return jsonify({"status": "ok"})

@app.route("/uncomplete_task", methods=["POST"])
def uncomplete_task():
    req_data = request.get_json() or {}
    item_text = req_data.get("item")

    if not item_text or not TASK_FILE.exists():
        return jsonify({"status": "error", "message": "Missing item"}), 400

    etl_uncomplete_task(str(TASK_FILE), item_text)
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    if not TASK_FILE.exists():
        TASK_FILE.write_text("! 10:30 - 11:00 Weekly Sync @admin #30-min\n* Dry Whites @home #wait\n")
    
    print("Serving Bootstrap 5 Dashboard at http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)