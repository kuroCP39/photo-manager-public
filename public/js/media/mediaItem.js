
import {
    isSelectionMode,
    toggleSelectedMedia,
    selectMedia,
    isMediaSelected
} from "../state.js";

import {
    updateMediaSelectionUI
} from "./mediaSelection.js";

import {
    changeMediaSelectionMode
} from "./media.js";

import {
    openViewer
} from "../viewer.js";

// 長押し判定時間
const LONG_PRESS_DURATION = 500;

// 長押し中に許容する指の移動距離
const LONG_PRESS_MOVE_THRESHOLD = 10;

// ============================================================
// メディア1件分のUI
// ============================================================

export function createMediaItem(media) {
    const item = document.createElement("div");

    item.className = "media-item";
    item.mediaData = media;

    const preview = document.createElement("div");
    preview.className = "media-preview";

    const thumbnailUrl =
        "/api/thumbnail?path=" +
        encodeURIComponent(media.path);

    // --------------------------------------------------
    // 選択チェックボックス
    // --------------------------------------------------

    const checkbox = document.createElement("input");

    checkbox.type = "checkbox";
    checkbox.className = "media-select-checkbox";
    checkbox.hidden = !isSelectionMode;

    checkbox.addEventListener("click", event => {
        event.stopPropagation();
    });

    checkbox.addEventListener("change", () => {
        toggleSelectedMedia(media.id);
        updateMediaItemSelection(item);
        updateMediaSelectionUI();
    });

    item.appendChild(checkbox);

    // --------------------------------------------------
    // プレビュー
    // --------------------------------------------------

    if (media.type === "image") {
        createImagePreview(preview, media, thumbnailUrl);
    } else if (media.type === "video") {
        createVideoPreview(preview, media, thumbnailUrl);
    }

    // --------------------------------------------------
    // 長押し処理
    // --------------------------------------------------

    let longPressTimer = null;
    let pointerStartX = 0;
    let pointerStartY = 0;
    let activePointerId = null;
    let suppressClick = false;

    function cancelLongPress() {
        if (longPressTimer !== null) {
            clearTimeout(longPressTimer);
            longPressTimer = null;
        }
    }

    item.addEventListener("pointerdown", event => {
        // マウスは左クリックのみ対象
        if (event.pointerType === "mouse" && event.button !== 0) {
            return;
        }

        // 既に選択モードの場合は長押し不要
        if (isSelectionMode) {
            return;
        }

        // チェックボックス上では開始しない
        if (event.target.closest(".media-select-checkbox")) {
            return;
        }

        cancelLongPress();

        activePointerId = event.pointerId;
        pointerStartX = event.clientX;
        pointerStartY = event.clientY;
        suppressClick = false;

        longPressTimer = setTimeout(() => {
            longPressTimer = null;

            if (activePointerId !== event.pointerId) {
                return;
            }

            suppressClick = true;

            // 選択モード開始
            changeMediaSelectionMode(true);

            // 長押しした写真を選択
            selectMedia(media.id);

            updateMediaItemSelection(item);
            updateMediaSelectionUI();

            // スマートフォンで触覚フィードバック
            if (navigator.vibrate) {
                navigator.vibrate(30);
            }
        }, LONG_PRESS_DURATION);
    });

    item.addEventListener("pointermove", event => {
        if (event.pointerId !== activePointerId) {
            return;
        }

        const distance = Math.hypot(
            event.clientX - pointerStartX,
            event.clientY - pointerStartY
        );

        if (distance > LONG_PRESS_MOVE_THRESHOLD) {
            cancelLongPress();
            activePointerId = null;
        }
    });

    item.addEventListener("pointerup", event => {
        if (event.pointerId !== activePointerId) {
            return;
        }

        cancelLongPress();
        activePointerId = null;
    });

    item.addEventListener("pointercancel", event => {
        if (event.pointerId !== activePointerId) {
            return;
        }

        cancelLongPress();
        activePointerId = null;
    });

    // 長押し時のブラウザメニューを抑制
    item.addEventListener("contextmenu", event => {
        if (event.pointerType === "touch" || suppressClick) {
            event.preventDefault();
        }
    });

    // --------------------------------------------------
    // メディアクリック
    // --------------------------------------------------

    item.addEventListener("click", () => {
        // 長押し直後のクリックを無視
        if (suppressClick) {
            suppressClick = false;
            return;
        }

        if (isSelectionMode) {
            toggleSelectedMedia(media.id);
            updateMediaItemSelection(item);
            updateMediaSelectionUI();
            return;
        }

        openViewer(media);
    });

    // --------------------------------------------------
    // 名前
    // --------------------------------------------------

    const name = document.createElement("div");
    name.className = "media-name";
    name.textContent = media.path;

    item.appendChild(preview);
    item.appendChild(name);

    updateMediaItemSelection(item);

    return item;
}

// ============================================================
// 画像プレビュー作成
// ============================================================

function createImagePreview(preview, media, thumbnailUrl) {
    const image = document.createElement("img");

    image.src = thumbnailUrl;
    image.alt = media.path;
    image.loading = "lazy";
    image.draggable = false;

    preview.appendChild(image);
}

// ============================================================
// 動画プレビュー作成
// ============================================================

function createVideoPreview(preview, media, thumbnailUrl) {
    const image = document.createElement("img");

    image.src = thumbnailUrl;
    image.alt = media.path;
    image.draggable = false;

    preview.appendChild(image);

    const playIcon = document.createElement("div");
    playIcon.className = "video-play-icon";
    playIcon.textContent = "▶";

    preview.appendChild(playIcon);
}

// ============================================================
// 選択状態
// ============================================================

export function updateMediaItemSelection(item) {
    const media = item.mediaData;

    if (!media) {
        return;
    }

    const selected = isMediaSelected(media.id);

    const checkbox = item.querySelector(
        ".media-select-checkbox"
    );

    if (checkbox) {
        checkbox.checked = selected;
    }

    item.classList.toggle("is-selected", selected);
}
