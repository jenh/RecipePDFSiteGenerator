// Granny's Recipes Frontend JavaScript

const API_BASE = '/api';

// Utility function to escape HTML text and attribute values
function escapeHtml(text) {
    if (text === null || text === undefined) return '';
    return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// State
let allRecipes = [];
let duplicateData = { total_groups: 0, total_duplicate_recipes: 0, extra_copies: 0, groups: [] };
let duplicateRecipeIds = new Set();
let currentRecipe = null;
let isEditing = false;
let currentRotation = 0;

// DOM Elements
const loadingEl = document.getElementById('loading');
const errorEl = document.getElementById('error');
const successEl = document.getElementById('success');
const recipesEl = document.getElementById('recipes');
const searchInputEl = document.getElementById('searchInput');
const categoryFilterEl = document.getElementById('categoryFilter');
const sortSelectEl = document.getElementById('sortSelect');
const dupesOnlyToggleEl = document.getElementById('dupesOnlyToggle');
const reviewOnlyToggleEl = document.getElementById('reviewOnlyToggle');
const reviewToggleLabelEl = document.getElementById('reviewToggleLabel');
const duplicatesBtn = document.getElementById('duplicatesBtn');
const clearFiltersBtn = document.getElementById('clearFiltersBtn');
const recipeStatsEl = document.getElementById('recipeStats');
const duplicatesModal = document.getElementById('duplicatesModal');
const duplicatesBody = document.getElementById('duplicatesBody');
const closeDuplicatesModalBtn = document.getElementById('closeDuplicatesModal');
const modal = document.getElementById('recipeModal');
const modalTitle = document.getElementById('modalTitle');
const recipeView = document.getElementById('recipeView');
const recipeEdit = document.getElementById('recipeEdit');
const closeModal = document.querySelector('.close');

// Lightbox elements
const lightbox = document.getElementById('lightbox');
const lightboxImage = document.getElementById('lightboxImage');
const lightboxClose = document.querySelector('.lightbox-close');

// Initialize app
document.addEventListener('DOMContentLoaded', function() {
    loadRecipes();
    setupEventListeners();
    setupExportButtons();
});

function setupEventListeners() {
    closeModal.addEventListener('click', closeRecipeModal);
    lightboxClose.addEventListener('click', closeLightbox);

    if (searchInputEl) {
        searchInputEl.addEventListener('input', applyFilters);
    }

    if (categoryFilterEl) {
        categoryFilterEl.addEventListener('change', applyFilters);
    }

    if (sortSelectEl) {
        sortSelectEl.addEventListener('change', applyFilters);
    }

    if (dupesOnlyToggleEl) {
        dupesOnlyToggleEl.addEventListener('change', applyFilters);
    }

    if (reviewOnlyToggleEl) {
        reviewOnlyToggleEl.addEventListener('change', applyFilters);
    }

    if (duplicatesBtn) {
        duplicatesBtn.addEventListener('click', openDuplicatesModal);
    }

    if (closeDuplicatesModalBtn) {
        closeDuplicatesModalBtn.addEventListener('click', closeDuplicatesModal);
    }

    if (clearFiltersBtn) {
        clearFiltersBtn.addEventListener('click', function() {
            if (searchInputEl) searchInputEl.value = '';
            if (categoryFilterEl) categoryFilterEl.value = '';
            if (dupesOnlyToggleEl) dupesOnlyToggleEl.checked = false;
            if (reviewOnlyToggleEl) reviewOnlyToggleEl.checked = false;
            applyFilters();
            if (searchInputEl) searchInputEl.focus();
        });
    }

    window.addEventListener('click', function(event) {
        if (event.target === modal) {
            closeRecipeModal();
        }
        if (event.target === duplicatesModal) {
            closeDuplicatesModal();
        }
        if (event.target === lightbox) {
            closeLightbox();
        }
    });

    // Keyboard navigation
    document.addEventListener('keydown', function(event) {
        if (lightbox.style.display === 'block') {
            if (event.key === 'Escape') {
                closeLightbox();
            } else if (event.key === 'ArrowLeft') {
                rotateImage(-90);
            } else if (event.key === 'ArrowRight') {
                rotateImage(90);
            } else if (event.key === 'r' || event.key === 'R') {
                resetImage();
            }
        } else if (event.key === 'Escape') {
            if (modal.style.display === 'block') {
                closeRecipeModal();
            } else if (duplicatesModal && duplicatesModal.style.display === 'block') {
                closeDuplicatesModal();
            }
        }
    });
}

function setupExportButtons() {
    const exportWebsiteBtn = document.getElementById('exportWebsiteBtn');
    const exportBookBtn = document.getElementById('exportBookBtn');
    const exportEpubBtn = document.getElementById('exportEpubBtn');

    if (exportWebsiteBtn) {
        exportWebsiteBtn.addEventListener('click', exportWebsite);
    }

    if (exportBookBtn) {
        exportBookBtn.addEventListener('click', exportBook);
    }

    if (exportEpubBtn) {
        exportEpubBtn.addEventListener('click', exportEpub);
    }
}

function showError(message) {
    errorEl.textContent = message;
    errorEl.style.display = 'block';
    successEl.style.display = 'none';
    setTimeout(() => {
        errorEl.style.display = 'none';
    }, 5000);
}

let successTimer = null;

function showSuccess(message, durationMs = 5000) {
    successEl.textContent = message;
    successEl.style.display = 'block';
    errorEl.style.display = 'none';
    if (successTimer) clearTimeout(successTimer);
    successTimer = setTimeout(() => {
        successEl.style.display = 'none';
    }, durationMs);
}

function showSuccessWithLinks(message, links = [], durationMs = 15000) {
    successEl.innerHTML = '';
    const textSpan = document.createElement('span');
    textSpan.textContent = message;
    successEl.appendChild(textSpan);

    links.forEach(link => {
        if (!link || !link.url) return;
        const spacer = document.createTextNode('  ');
        const a = document.createElement('a');
        a.href = link.url;
        a.textContent = link.label;
        if (link.download) {
            a.setAttribute('download', link.download);
        }
        a.style.fontWeight = 'bold';
        a.style.color = '#155724';
        a.style.textDecoration = 'underline';
        successEl.appendChild(spacer);
        successEl.appendChild(a);
    });

    successEl.style.display = 'block';
    errorEl.style.display = 'none';
    if (successTimer) clearTimeout(successTimer);
    successTimer = setTimeout(() => {
        successEl.style.display = 'none';
    }, durationMs);
}

function triggerDownload(url, filename) {
    const a = document.createElement('a');
    a.href = url;
    if (filename) {
        a.setAttribute('download', filename);
    }
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
}

function formatFileSize(bytes) {
    if (!bytes) return '';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function showLoading(show = true) {
    loadingEl.style.display = show ? 'block' : 'none';
}

async function apiCall(endpoint, options = {}) {
    try {
        const response = await fetch(`${API_BASE}${endpoint}`, {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            ...options
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        return await response.json();
    } catch (error) {
        console.error('API call failed:', error);
        throw error;
    }
}

async function loadRecipes() {
    try {
        showLoading(true);
        const [recipes, dupes] = await Promise.all([
            apiCall('/recipes'),
            apiCall('/duplicates').catch(() => ({ total_groups: 0, total_duplicate_recipes: 0, extra_copies: 0, groups: [] }))
        ]);
        allRecipes = recipes.sort((a, b) =>
            (a.title || '').localeCompare(b.title || '', undefined, { sensitivity: 'base' })
        );
        updateDuplicateState(dupes);
        updateReviewCount(allRecipes);
        populateCategoryFilter(allRecipes);
        applyFilters();
    } catch (error) {
        showError('Failed to load recipes: ' + error.message);
    } finally {
        showLoading(false);
    }
}

function updateDuplicateState(dupes) {
    duplicateData = dupes || { total_groups: 0, total_duplicate_recipes: 0, extra_copies: 0, groups: [] };
    duplicateRecipeIds = new Set();
    (duplicateData.groups || []).forEach(group => {
        (group.recipes || []).forEach(r => duplicateRecipeIds.add(r.id));
    });

    if (duplicatesBtn) {
        duplicatesBtn.textContent = duplicateData.total_groups > 0
            ? `Duplicates (${duplicateData.total_groups})`
            : 'Duplicates (0)';
    }

    if (duplicatesModal && duplicatesModal.style.display === 'block') {
        renderDuplicatesModal();
    }
}

async function openDuplicatesModal() {
    if (!duplicatesModal) return;
    duplicatesModal.style.display = 'block';
    duplicatesBody.innerHTML = '<div class="loading">Scanning recipes for duplicates...</div>';

    try {
        const dupes = await apiCall('/duplicates');
        updateDuplicateState(dupes);
        renderDuplicatesModal();
        applyFilters();
    } catch (error) {
        duplicatesBody.innerHTML = `<p class="error">Failed to check duplicates: ${escapeHtml(error.message)}</p>`;
    }
}

function closeDuplicatesModal() {
    if (duplicatesModal) {
        duplicatesModal.style.display = 'none';
    }
}

function renderDuplicatesModal() {
    if (!duplicatesBody) return;
    const groups = duplicateData.groups || [];

    if (groups.length === 0) {
        duplicatesBody.innerHTML = '<div class="dupe-summary">No duplicate recipes detected! Everything looks clean.</div>';
        return;
    }

    const summaryHtml = `
        <div class="dupe-summary">
            Found <strong>${duplicateData.total_groups}</strong> potential duplicate ${duplicateData.total_groups === 1 ? 'group' : 'groups'}
            (${duplicateData.total_duplicate_recipes} recipes total, <strong>${duplicateData.extra_copies}</strong> extra ${duplicateData.extra_copies === 1 ? 'copy' : 'copies'}).
            Compare entries below, view details, or delete redundant copies.
        </div>
    `;

    const groupsHtml = groups.map(group => {
        const metrics = [
            `${Math.round((group.max_title_similarity || 0) * 100)}% title`,
            `${Math.round((group.max_ingredient_similarity || 0) * 100)}% ingredients`
        ];
        if ((group.max_direction_similarity || 0) >= 0.5) {
            metrics.push(`${Math.round(group.max_direction_similarity * 100)}% steps`);
        }

        return `
            <div class="dupe-group">
                <div class="dupe-group-header">
                    <span class="dupe-reason-badge dupe-reason-${escapeHtml(group.reason)}">${escapeHtml(group.label)}</span>
                    <span class="dupe-metrics">${metrics.join(' · ')}</span>
                </div>
                <div class="dupe-cards">
                    ${group.recipes.map(r => `
                        <div class="dupe-card">
                            <div class="dupe-card-top">
                                ${r.photo
                                    ? `<img class="dupe-thumb" src="${API_BASE}${escapeHtml(r.photo)}" alt="${escapeHtml(r.title)}" data-photo-url="${API_BASE}${escapeHtml(r.photo)}">`
                                    : '<div class="dupe-thumb-placeholder">No<br>Image</div>'}
                                <div>
                                    <div class="dupe-card-title">${escapeHtml(r.title)}</div>
                                    <div class="dupe-card-id">${escapeHtml(r.filename || r.id)}</div>
                                </div>
                            </div>
                            <div class="dupe-card-meta">
                                ${r.ingredient_count} ${r.ingredient_count === 1 ? 'ingredient' : 'ingredients'} ·
                                ${r.direction_count} ${r.direction_count === 1 ? 'step' : 'steps'}
                                ${r.has_notes ? ' · Has notes' : ''}
                                ${r.source ? `<br>Source: ${escapeHtml(r.source)}` : ''}
                            </div>
                            <div class="dupe-card-actions">
                                <button type="button" class="dupe-view-btn" data-recipe-id="${escapeHtml(r.id)}">View</button>
                                <button type="button" class="dupe-delete-btn" data-recipe-id="${escapeHtml(r.id)}" data-recipe-title="${escapeHtml(r.title)}">Delete</button>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
    }).join('');

    duplicatesBody.innerHTML = summaryHtml + groupsHtml;

    duplicatesBody.querySelectorAll('.dupe-thumb').forEach(img => {
        img.addEventListener('click', () => openLightbox(img.getAttribute('data-photo-url')));
    });

    duplicatesBody.querySelectorAll('.dupe-view-btn').forEach(btn => {
        btn.addEventListener('click', () => openRecipe(btn.getAttribute('data-recipe-id')));
    });

    duplicatesBody.querySelectorAll('.dupe-delete-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            deleteDuplicateRecipe(
                btn.getAttribute('data-recipe-id'),
                btn.getAttribute('data-recipe-title')
            );
        });
    });
}

async function deleteDuplicateRecipe(recipeId, title) {
    if (!confirm(`Delete "${title}" (${recipeId}.xml)? This cannot be undone.`)) {
        return;
    }

    try {
        await apiCall(`/recipes/${encodeURIComponent(recipeId)}`, { method: 'DELETE' });
        showSuccess(`Deleted "${title}"`);
        if (currentRecipe && currentRecipe.id === recipeId) {
            closeRecipeModal();
            currentRecipe = null;
        }
        await loadRecipes();
    } catch (error) {
        showError('Failed to delete recipe: ' + error.message);
    }
}

function populateCategoryFilter(recipes) {
    if (!categoryFilterEl) return;

    const currentValue = categoryFilterEl.value;
    const categoryMap = new Map();

    recipes.forEach(recipe => {
        (recipe.categories || []).forEach(cat => {
            if (cat && cat.trim()) {
                const trimmed = cat.trim();
                const key = trimmed.toLowerCase();
                if (!categoryMap.has(key)) {
                    categoryMap.set(key, trimmed);
                }
            }
        });
    });

    const sortedCategories = Array.from(categoryMap.entries())
        .sort((a, b) => a[1].localeCompare(b[1], undefined, { sensitivity: 'base' }));

    categoryFilterEl.innerHTML = '<option value="">All Categories</option>' +
        sortedCategories.map(([key, label]) =>
            `<option value="${escapeHtml(key)}">${escapeHtml(label)}</option>`
        ).join('');

    if (currentValue && categoryMap.has(currentValue)) {
        categoryFilterEl.value = currentValue;
    }
}

function buildRecipeSearchText(recipe) {
    const parts = [
        recipe.title,
        recipe.description,
        recipe.source,
        recipe.notes,
        ...(recipe.categories || []),
        ...(recipe.directions || []),
        ...(recipe.ingredients || []).map(ing => `${ing.amount || ''} ${ing.unit || ''} ${ing.item || ''} ${ing.prep || ''}`)
    ];
    return parts.filter(Boolean).join(' ').toLowerCase();
}

function updateReviewCount(recipes) {
    if (!reviewToggleLabelEl) return;
    const count = recipes.filter(r => r.needs_review).length;
    reviewToggleLabelEl.textContent = count > 0 ? `Needs review (${count})` : 'Needs review (0)';
}

function applyFilters() {
    const query = (searchInputEl ? searchInputEl.value : '').trim().toLowerCase();
    const selectedCategory = categoryFilterEl ? categoryFilterEl.value : '';
    const dupesOnly = Boolean(dupesOnlyToggleEl && dupesOnlyToggleEl.checked);
    const reviewOnly = Boolean(reviewOnlyToggleEl && reviewOnlyToggleEl.checked);
    const terms = query ? query.split(/\s+/).filter(Boolean) : [];

    const filtered = allRecipes.filter(recipe => {
        if (dupesOnly && !duplicateRecipeIds.has(recipe.id)) {
            return false;
        }

        if (reviewOnly && !recipe.needs_review) {
            return false;
        }

        if (selectedCategory) {
            const recipeCategories = (recipe.categories || []).map(c => (c || '').trim().toLowerCase());
            if (!recipeCategories.includes(selectedCategory)) {
                return false;
            }
        }

        if (terms.length > 0) {
            const haystack = buildRecipeSearchText(recipe);
            return terms.every(term => haystack.includes(term));
        }

        return true;
    });

    if (recipeStatsEl) {
        if (allRecipes.length === 0) {
            recipeStatsEl.textContent = 'No recipes loaded yet.';
        } else if (filtered.length === allRecipes.length) {
            recipeStatsEl.textContent = `Showing all ${allRecipes.length} recipes`;
        } else {
            recipeStatsEl.textContent = `Showing ${filtered.length} of ${allRecipes.length} recipes`;
        }
    }

    displayRecipes(filtered, Boolean(query || selectedCategory || dupesOnly || reviewOnly));
}

const CHAPTER_ORDER = [
    'Appetizers & Dips',
    'Soups, Stews & Gumbos',
    'Seafood',
    'Poultry & Meat',
    'Sides & Casseroles',
    'Breads & Breakfast',
    'Sauces & Fundamentals',
    'Desserts & Sweets',
    'Other Favorites'
];

function getChapterRank(chapter) {
    const idx = CHAPTER_ORDER.indexOf(chapter || 'Other Favorites');
    return idx === -1 ? CHAPTER_ORDER.length : idx;
}

function renderRecipeCardHtml(recipe) {
    return `
        <div class="recipe-card" data-recipe-id="${escapeHtml(recipe.id)}">
            <div class="recipe-image">
                ${recipe.photo ?
                    `<div class="recipe-image-clickable" data-photo-url="${escapeHtml(API_BASE + recipe.photo)}">
                        <img src="${escapeHtml(API_BASE + recipe.photo)}" alt="${escapeHtml(recipe.title)}">
                    </div>` : 'No Image'}
            </div>
            <div class="recipe-content">
                <div class="recipe-title">${escapeHtml(recipe.title || 'Untitled Recipe')}</div>
                <div class="recipe-meta">
                    ${recipe.yield ? `Serves: ${escapeHtml(recipe.yield)} | ` : ''}
                    ${recipe.preptime ? `Prep: ${escapeHtml(recipe.preptime)} | ` : ''}
                    ${recipe.cooktime ? `Cook: ${escapeHtml(recipe.cooktime)}` : ''}
                </div>
                <div class="recipe-description">${escapeHtml(recipe.description || '')}</div>
                ${(recipe.needs_review || duplicateRecipeIds.has(recipe.id) || (recipe.categories && recipe.categories.length > 0)) ? `
                    <div class="recipe-categories">
                        ${recipe.needs_review ? `<span class="review-tag" title="${escapeHtml(recipe.review_reason || 'Needs review')}">Needs review</span>` : ''}
                        ${duplicateRecipeIds.has(recipe.id) ? '<span class="dupe-tag">Possible dupe</span>' : ''}
                        ${(recipe.categories || []).slice(0, 4).map(cat => `<span class="category-tag">${escapeHtml(cat)}</span>`).join('')}
                    </div>
                ` : ''}
            </div>
        </div>
    `;
}

function displayRecipes(recipes, hasActiveFilter = false) {
    if (recipes.length === 0) {
        recipesEl.innerHTML = hasActiveFilter
            ? '<p>No recipes match your search. Try different keywords or click Clear.</p>'
            : '<p>No recipes found. Process some photos first!</p>';
        return;
    }

    const sortMode = sortSelectEl ? sortSelectEl.value : 'title';
    if (sortMode === 'chapter') {
        const groups = new Map();
        recipes.forEach(recipe => {
            const chapter = recipe.chapter || 'Other Favorites';
            if (!groups.has(chapter)) groups.set(chapter, []);
            groups.get(chapter).push(recipe);
        });

        const sortedChapters = Array.from(groups.keys()).sort((a, b) => getChapterRank(a) - getChapterRank(b));
        recipesEl.innerHTML = sortedChapters.map(chapter => {
            const items = groups.get(chapter).sort((a, b) =>
                (a.title || '').localeCompare(b.title || '', undefined, { sensitivity: 'base' })
            );
            return `
                <h2 class="chapter-heading">${escapeHtml(chapter)} <span>(${items.length})</span></h2>
                ${items.map(renderRecipeCardHtml).join('')}
            `;
        }).join('');
    } else {
        recipesEl.innerHTML = recipes.map(renderRecipeCardHtml).join('');
    }

    recipesEl.querySelectorAll('.recipe-image-clickable').forEach(el => {
        el.addEventListener('click', function(event) {
            event.stopPropagation();
            openLightbox(this.getAttribute('data-photo-url'));
        });
    });

    // Add click event listeners
    const recipeCards = recipesEl.querySelectorAll('.recipe-card');
    recipeCards.forEach(card => {
        card.addEventListener('click', function() {
            const recipeId = this.getAttribute('data-recipe-id');
            openRecipe(recipeId);
        });
    });
}

async function openRecipe(recipeId) {
    try {
        const recipe = await apiCall(`/recipes/${encodeURIComponent(recipeId)}`);
        currentRecipe = recipe;
        displayRecipeDetails(recipe);
        modal.style.display = 'block';
    } catch (error) {
        showError('Failed to load recipe: ' + error.message);
    }
}

function displayRecipeDetails(recipe) {
    modalTitle.textContent = recipe.title || 'Untitled Recipe';

    const ingredients = recipe.ingredients || [];
    const directions = recipe.directions || [];
    const photoUrl = recipe.photo ? `${API_BASE}${recipe.photo}` : '';

    recipeView.innerHTML = `
        <div class="recipe-view-actions" style="margin-bottom: 1rem;">
            <button class="edit-btn" onclick="startEditing()">Edit Recipe</button>
            <button class="edit-btn" onclick="window.print()" style="background: #2c5282;">Print Page</button>
        </div>

        ${recipe.needs_review ? `
            <div class="review-banner">
                <div><strong>Needs review:</strong> ${escapeHtml(recipe.review_reason || 'Check completeness and accuracy.')}</div>
                <button type="button" class="mark-reviewed-btn" id="markReviewedBtn">Mark reviewed</button>
            </div>
        ` : ''}

        ${photoUrl ? `
            <div class="recipe-photo-section">
                <h3>Original Recipe Photo</h3>
                <div class="recipe-photo-container">
                    <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(recipe.title)}" data-photo-url="${escapeHtml(photoUrl)}">
                </div>
                <p style="font-size: 0.9rem; color: #666; margin-top: 0.5rem;">Click image to enlarge and rotate</p>
            </div>
        ` : ''}

        <div class="recipe-details">
            <div class="ingredients">
                <h3>Ingredients ${recipe.yield ? `(${escapeHtml(recipe.yield)})` : ''}</h3>
                ${ingredients.map(ing => `
                    <div class="ingredient-item">
                        ${escapeHtml(ing.amount)} ${escapeHtml(ing.unit)} ${escapeHtml(ing.item)} ${ing.prep ? `(${escapeHtml(ing.prep)})` : ''}
                    </div>
                `).join('')}
            </div>

            <div class="directions">
                <h3>Instructions</h3>
                ${directions.map((step, index) => `
                    <div class="direction-step">
                        <strong>${index + 1}.</strong> ${escapeHtml(step)}
                    </div>
                `).join('')}
            </div>
        </div>

        ${recipe.notes ? `
            <div style="margin-top: 2rem; padding: 1rem; background: #f4f7fa; border-radius: 8px;">
                <h3>Notes</h3>
                <p>${escapeHtml(recipe.notes)}</p>
            </div>
        ` : ''}

        <div style="margin-top: 2rem; padding: 1rem; background: #f0f0f0; border-radius: 8px; font-size: 0.9rem;">
            <strong>Recipe Info:</strong>
            ${recipe.source ? `Source: ${escapeHtml(recipe.source)} | ` : ''}
            ${recipe.date ? `Date: ${escapeHtml(recipe.date)}` : ''}
        </div>
    `;

    const detailImg = recipeView.querySelector('.recipe-photo-container img');
    if (detailImg) {
        detailImg.addEventListener('click', () => openLightbox(detailImg.getAttribute('data-photo-url')));
    }

    const markReviewedBtn = document.getElementById('markReviewedBtn');
    if (markReviewedBtn) {
        markReviewedBtn.addEventListener('click', clearReviewFlag);
    }

    recipeEdit.style.display = 'none';
    recipeView.style.display = 'block';
}

async function clearReviewFlag() {
    if (!currentRecipe) return;
    try {
        const updated = {
            ...currentRecipe,
            needs_review: false,
            is_fragment: false,
            inferred_ingredients: false,
            continuation_of: '',
            review_reason: ''
        };
        await apiCall(`/recipes/${encodeURIComponent(currentRecipe.id)}`, {
            method: 'PUT',
            body: JSON.stringify(updated)
        });
        currentRecipe = updated;
        displayRecipeDetails(updated);
        showSuccess('Cleared review flag.');
        await loadRecipes();
    } catch (error) {
        showError('Failed to update review status: ' + error.message);
    }
}

function startEditing() {
    if (!currentRecipe) return;

    const recipe = currentRecipe;
    const ingredients = recipe.ingredients || [];
    const directions = recipe.directions || [];

    recipeEdit.innerHTML = `
        <div style="margin-bottom: 1rem;">
            <button class="save-btn" onclick="saveRecipe()">Save Changes</button>
            <button class="cancel-btn" onclick="cancelEditing()">Cancel</button>
        </div>

        <div class="form-group">
            <label for="editTitle">Recipe Title</label>
            <input type="text" id="editTitle" value="${escapeHtml(recipe.title || '')}" required>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 1rem;">
            <div class="form-group">
                <label for="editYield">Serves</label>
                <input type="text" id="editYield" value="${escapeHtml(recipe.yield || '')}">
            </div>
            <div class="form-group">
                <label for="editPreptime">Prep Time</label>
                <input type="text" id="editPreptime" value="${escapeHtml(recipe.preptime || '')}">
            </div>
            <div class="form-group">
                <label for="editCooktime">Cook Time</label>
                <input type="text" id="editCooktime" value="${escapeHtml(recipe.cooktime || '')}">
            </div>
        </div>

        <div class="form-group">
            <label for="editDescription">Description</label>
            <textarea id="editDescription">${escapeHtml(recipe.description || '')}</textarea>
        </div>

        <div class="form-group">
            <label>Ingredients</label>
            <div class="ingredients-editor" id="ingredientsEditor">
                ${ingredients.map((ing, index) => `
                    <div class="ingredient-row">
                        <input type="text" placeholder="Amount" value="${escapeHtml(ing.amount || '')}" data-field="amount" data-index="${index}" style="width: 80px;">
                        <input type="text" placeholder="Unit" value="${escapeHtml(ing.unit || '')}" data-field="unit" data-index="${index}" style="width: 80px;">
                        <input type="text" placeholder="Ingredient" value="${escapeHtml(ing.item || '')}" data-field="item" data-index="${index}" style="flex: 1;">
                        <input type="text" placeholder="Prep" value="${escapeHtml(ing.prep || '')}" data-field="prep" data-index="${index}" style="width: 100px;">
                        <button class="remove-btn" onclick="removeIngredient(${index})">×</button>
                    </div>
                `).join('')}
            </div>
            <button class="add-btn" onclick="addIngredient()">Add Ingredient</button>
        </div>

        <div class="form-group">
            <label>Instructions</label>
            <div class="directions-editor" id="directionsEditor">
                ${directions.map((step, index) => `
                    <div class="direction-row">
                        <span style="margin-right: 0.5rem; font-weight: bold;">${index + 1}.</span>
                        <textarea data-index="${index}" style="flex: 1; min-height: 60px;">${escapeHtml(step)}</textarea>
                        <button class="remove-btn" onclick="removeDirection(${index})">×</button>
                    </div>
                `).join('')}
            </div>
            <button class="add-btn" onclick="addDirection()">Add Step</button>
        </div>

        <div class="form-group">
            <label for="editNotes">Notes</label>
            <textarea id="editNotes">${escapeHtml(recipe.notes || '')}</textarea>
        </div>
    `;

    recipeView.style.display = 'none';
    recipeEdit.style.display = 'block';
    isEditing = true;
}

function addIngredient() {
    const editor = document.getElementById('ingredientsEditor');
    const index = editor.children.length;

    const row = document.createElement('div');
    row.className = 'ingredient-row';
    row.innerHTML = `
        <input type="text" placeholder="Amount" value="" data-field="amount" data-index="${index}" style="width: 80px;">
        <input type="text" placeholder="Unit" value="" data-field="unit" data-index="${index}" style="width: 80px;">
        <input type="text" placeholder="Ingredient" value="" data-field="item" data-index="${index}" style="flex: 1;">
        <input type="text" placeholder="Prep" value="" data-field="prep" data-index="${index}" style="width: 100px;">
        <button class="remove-btn" onclick="removeIngredient(${index})">×</button>
    `;

    editor.appendChild(row);
    updateIngredientIndices();
}

function removeIngredient(index) {
    const editor = document.getElementById('ingredientsEditor');
    const rows = editor.children;
    if (rows[index]) {
        rows[index].remove();
        updateIngredientIndices();
    }
}

function updateIngredientIndices() {
    const editor = document.getElementById('ingredientsEditor');
    Array.from(editor.children).forEach((row, index) => {
        Array.from(row.querySelectorAll('input')).forEach(input => {
            input.setAttribute('data-index', index);
        });
        const removeBtn = row.querySelector('.remove-btn');
        if (removeBtn) {
            removeBtn.setAttribute('onclick', `removeIngredient(${index})`);
        }
    });
}

function addDirection() {
    const editor = document.getElementById('directionsEditor');
    const index = editor.children.length;

    const row = document.createElement('div');
    row.className = 'direction-row';
    row.innerHTML = `
        <span style="margin-right: 0.5rem; font-weight: bold;">${index + 1}.</span>
        <textarea data-index="${index}" style="flex: 1; min-height: 60px;"></textarea>
        <button class="remove-btn" onclick="removeDirection(${index})">×</button>
    `;

    editor.appendChild(row);
    updateDirectionIndices();
}

function removeDirection(index) {
    const editor = document.getElementById('directionsEditor');
    const rows = editor.children;
    if (rows[index]) {
        rows[index].remove();
        updateDirectionIndices();
    }
}

function updateDirectionIndices() {
    const editor = document.getElementById('directionsEditor');
    Array.from(editor.children).forEach((row, index) => {
        const numberSpan = row.querySelector('span');
        if (numberSpan) {
            numberSpan.textContent = `${index + 1}.`;
        }
        const textarea = row.querySelector('textarea');
        if (textarea) {
            textarea.setAttribute('data-index', index);
        }
        const removeBtn = row.querySelector('.remove-btn');
        if (removeBtn) {
            removeBtn.setAttribute('onclick', `removeDirection(${index})`);
        }
    });
}

async function saveRecipe() {
    if (!currentRecipe) return;

    try {
        // Collect form data
        const updatedRecipe = {
            id: currentRecipe.id,
            filename: currentRecipe.filename,
            photo: currentRecipe.photo,
            photo_file: currentRecipe.photo_file,
            needs_review: currentRecipe.needs_review,
            review_reason: currentRecipe.review_reason,
            is_fragment: currentRecipe.is_fragment,
            inferred_ingredients: currentRecipe.inferred_ingredients,
            continuation_of: currentRecipe.continuation_of,
            title: document.getElementById('editTitle').value,
            yield: document.getElementById('editYield').value,
            preptime: document.getElementById('editPreptime').value,
            cooktime: document.getElementById('editCooktime').value,
            description: document.getElementById('editDescription').value,
            notes: document.getElementById('editNotes').value,
            source: currentRecipe.source,
            date: currentRecipe.date,
            categories: currentRecipe.categories || [],
            ingredients: [],
            directions: []
        };

        // Collect ingredients
        const ingredientInputs = document.querySelectorAll('#ingredientsEditor .ingredient-row');
        ingredientInputs.forEach(row => {
            const inputs = row.querySelectorAll('input');
            const ingredient = {
                amount: inputs[0].value,
                unit: inputs[1].value,
                item: inputs[2].value,
                prep: inputs[3].value
            };
            if (ingredient.item.trim()) {
                updatedRecipe.ingredients.push(ingredient);
            }
        });

        // Collect directions
        const directionTextareas = document.querySelectorAll('#directionsEditor textarea');
        directionTextareas.forEach(textarea => {
            const step = textarea.value.trim();
            if (step) {
                updatedRecipe.directions.push(step);
            }
        });

        // Save to API
        await apiCall(`/recipes/${currentRecipe.id}`, {
            method: 'PUT',
            body: JSON.stringify(updatedRecipe)
        });

        // Update current recipe and display
        currentRecipe = updatedRecipe;
        displayRecipeDetails(updatedRecipe);

        // Refresh the main recipe list
        loadRecipes();

    } catch (error) {
        showError('Failed to save recipe: ' + error.message);
    }
}

function cancelEditing() {
    displayRecipeDetails(currentRecipe);
    isEditing = false;
}

function closeRecipeModal() {
    modal.style.display = 'none';
    currentRecipe = null;
    isEditing = false;
}

// Lightbox functions
function openLightbox(imageSrc) {
    lightboxImage.src = imageSrc;
    lightbox.style.display = 'block';
    currentRotation = 0;
    resetImage();
}

function closeLightbox() {
    lightbox.style.display = 'none';
    lightboxImage.src = '';
    currentRotation = 0;
}

function rotateImage(degrees) {
    currentRotation += degrees;
    lightboxImage.style.transform = `rotate(${currentRotation}deg)`;
}

function resetImage() {
    currentRotation = 0;
    lightboxImage.style.transform = 'rotate(0deg)';
}

// Export functions
async function exportWebsite() {
    const btn = event.target;
    const originalText = btn.textContent;

    try {
        btn.disabled = true;
        btn.textContent = '⏳ Exporting...';

        const response = await apiCall('/export/website', {
            method: 'POST'
        });

        if (response.success) {
            showSuccess(`✓ ${response.message} Check the exports/website directory.`);
        } else {
            showError(`Export failed: ${response.error}`);
        }

    } catch (error) {
        showError('Website export failed: ' + error.message);
    } finally {
        btn.disabled = false;
        btn.textContent = originalText;
    }
}

async function exportBook(event) {
    const btn = (event && event.currentTarget) || document.getElementById('exportBookBtn');
    const originalText = btn ? btn.textContent : '📖 Export Book';

    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = '⏳ Building PDF...';
        }

        const response = await apiCall('/export/book', {
            method: 'POST'
        });

        if (response.success) {
            const downloadUrl = response.download_url ? `${API_BASE}${response.download_url}` : null;
            const texUrl = response.tex_download_url ? `${API_BASE}${response.tex_download_url}` : null;
            const sizeLabel = response.size_bytes ? ` (${formatFileSize(response.size_bytes)})` : '';

            if (downloadUrl) {
                triggerDownload(downloadUrl, response.filename || 'GrannysRecipes-Cookbook.pdf');
            }

            const links = [];
            if (downloadUrl) {
                links.push({
                    url: downloadUrl,
                    label: response.format === 'tex' ? 'Download .tex' : 'Download PDF again',
                    download: response.filename || 'GrannysRecipes-Cookbook.pdf'
                });
            }
            if (texUrl && texUrl !== downloadUrl) {
                links.push({
                    url: texUrl,
                    label: 'Download LaTeX (.tex)',
                    download: 'cookbook.tex'
                });
            }

            showSuccessWithLinks(`✓ ${response.message}${sizeLabel}`, links, 15000);
        } else {
            showError(`Export failed: ${response.error}`);
        }

    } catch (error) {
        showError('Book export failed: ' + error.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = originalText;
        }
    }
}

async function exportEpub(event) {
    const btn = (event && event.currentTarget) || document.getElementById('exportEpubBtn');
    const originalText = btn ? btn.textContent : '📲 Export EPUB';

    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = '⏳ Building EPUB...';
        }

        const response = await apiCall('/export/epub', {
            method: 'POST'
        });

        if (response.success) {
            const downloadUrl = response.download_url ? `${API_BASE}${response.download_url}` : null;
            const sizeLabel = response.size_bytes ? ` (${formatFileSize(response.size_bytes)})` : '';
            const filename = response.filename || 'GrannysRecipes-Cookbook.epub';

            if (downloadUrl) {
                triggerDownload(downloadUrl, filename);
            }

            const links = downloadUrl
                ? [{ url: downloadUrl, label: 'Download EPUB again', download: filename }]
                : [];
            showSuccessWithLinks(`✓ ${response.message}${sizeLabel}`, links, 15000);
        } else {
            showError(`EPUB export failed: ${response.error}`);
        }
    } catch (error) {
        showError('EPUB export failed: ' + error.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = originalText;
        }
    }
}