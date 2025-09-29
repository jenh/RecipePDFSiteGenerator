// Granny's Recipes Frontend JavaScript

const API_BASE = 'http://localhost:5001/api';

// Utility function to escape HTML
function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// State
let currentRecipe = null;
let isEditing = false;
let currentRotation = 0;

// DOM Elements
const loadingEl = document.getElementById('loading');
const errorEl = document.getElementById('error');
const successEl = document.getElementById('success');
const recipesEl = document.getElementById('recipes');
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

    window.addEventListener('click', function(event) {
        if (event.target === modal) {
            closeRecipeModal();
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
        }
    });
}

function setupExportButtons() {
    const exportWebsiteBtn = document.getElementById('exportWebsiteBtn');
    const exportBookBtn = document.getElementById('exportBookBtn');

    if (exportWebsiteBtn) {
        exportWebsiteBtn.addEventListener('click', exportWebsite);
    }

    if (exportBookBtn) {
        exportBookBtn.addEventListener('click', exportBook);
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

function showSuccess(message) {
    successEl.textContent = message;
    successEl.style.display = 'block';
    errorEl.style.display = 'none';
    setTimeout(() => {
        successEl.style.display = 'none';
    }, 5000);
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
        const recipes = await apiCall('/recipes');
        displayRecipes(recipes);
    } catch (error) {
        showError('Failed to load recipes: ' + error.message);
    } finally {
        showLoading(false);
    }
}

function displayRecipes(recipes) {
    if (recipes.length === 0) {
        recipesEl.innerHTML = '<p>No recipes found. Process some photos first!</p>';
        return;
    }

    recipesEl.innerHTML = recipes.map(recipe => `
        <div class="recipe-card" data-recipe-id="${escapeHtml(recipe.id)}">
            <div class="recipe-image">
                ${recipe.photo ?
                    `<div class="recipe-image-clickable" onclick="event.stopPropagation(); openLightbox('${API_BASE}${recipe.photo}')">
                        <img src="${API_BASE}${recipe.photo}" alt="${escapeHtml(recipe.title)}">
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
            </div>
        </div>
    `).join('');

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
        const recipe = await apiCall(`/recipes/${recipeId}`);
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

    recipeView.innerHTML = `
        <div style="margin-bottom: 1rem;">
            <button class="edit-btn" onclick="startEditing()">Edit Recipe</button>
        </div>

        ${recipe.photo ? `
            <div class="recipe-photo-section">
                <h3>Original Recipe Photo</h3>
                <div class="recipe-photo-container">
                    <img src="${API_BASE}${recipe.photo}" alt="${escapeHtml(recipe.title)}" onclick="openLightbox('${API_BASE}${recipe.photo}')">
                </div>
                <p style="font-size: 0.9rem; color: #666; margin-top: 0.5rem;">Click image to enlarge and rotate</p>
            </div>
        ` : ''}

        <div class="recipe-details">
            <div class="ingredients">
                <h3>Ingredients ${recipe.yield ? `(${recipe.yield})` : ''}</h3>
                ${ingredients.map(ing => `
                    <div class="ingredient-item">
                        ${ing.amount} ${ing.unit} ${ing.item} ${ing.prep ? `(${ing.prep})` : ''}
                    </div>
                `).join('')}
            </div>

            <div class="directions">
                <h3>Instructions</h3>
                ${directions.map((step, index) => `
                    <div class="direction-step">
                        <strong>${index + 1}.</strong> ${step}
                    </div>
                `).join('')}
            </div>
        </div>

        ${recipe.notes ? `
            <div style="margin-top: 2rem; padding: 1rem; background: #f9f7f4; border-radius: 8px;">
                <h3>Notes</h3>
                <p>${recipe.notes}</p>
            </div>
        ` : ''}

        <div style="margin-top: 2rem; padding: 1rem; background: #f0f0f0; border-radius: 8px; font-size: 0.9rem;">
            <strong>Recipe Info:</strong>
            ${recipe.source ? `Source: ${recipe.source} | ` : ''}
            ${recipe.date ? `Date: ${recipe.date}` : ''}
        </div>
    `;

    recipeEdit.style.display = 'none';
    recipeView.style.display = 'block';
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
            <input type="text" id="editTitle" value="${recipe.title || ''}" required>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 1rem;">
            <div class="form-group">
                <label for="editYield">Serves</label>
                <input type="text" id="editYield" value="${recipe.yield || ''}">
            </div>
            <div class="form-group">
                <label for="editPreptime">Prep Time</label>
                <input type="text" id="editPreptime" value="${recipe.preptime || ''}">
            </div>
            <div class="form-group">
                <label for="editCooktime">Cook Time</label>
                <input type="text" id="editCooktime" value="${recipe.cooktime || ''}">
            </div>
        </div>

        <div class="form-group">
            <label for="editDescription">Description</label>
            <textarea id="editDescription">${recipe.description || ''}</textarea>
        </div>

        <div class="form-group">
            <label>Ingredients</label>
            <div class="ingredients-editor" id="ingredientsEditor">
                ${ingredients.map((ing, index) => `
                    <div class="ingredient-row">
                        <input type="text" placeholder="Amount" value="${ing.amount || ''}" data-field="amount" data-index="${index}" style="width: 80px;">
                        <input type="text" placeholder="Unit" value="${ing.unit || ''}" data-field="unit" data-index="${index}" style="width: 80px;">
                        <input type="text" placeholder="Ingredient" value="${ing.item || ''}" data-field="item" data-index="${index}" style="flex: 1;">
                        <input type="text" placeholder="Prep" value="${ing.prep || ''}" data-field="prep" data-index="${index}" style="width: 100px;">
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
                        <textarea data-index="${index}" style="flex: 1; min-height: 60px;">${step}</textarea>
                        <button class="remove-btn" onclick="removeDirection(${index})">×</button>
                    </div>
                `).join('')}
            </div>
            <button class="add-btn" onclick="addDirection()">Add Step</button>
        </div>

        <div class="form-group">
            <label for="editNotes">Notes</label>
            <textarea id="editNotes">${recipe.notes || ''}</textarea>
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

async function exportBook() {
    const btn = event.target;
    const originalText = btn.textContent;

    try {
        btn.disabled = true;
        btn.textContent = '⏳ Exporting...';

        const response = await apiCall('/export/book', {
            method: 'POST'
        });

        if (response.success) {
            showSuccess(`✓ ${response.message} Check the exports/book directory.`);
        } else {
            showError(`Export failed: ${response.error}`);
        }

    } catch (error) {
        showError('Book export failed: ' + error.message);
    } finally {
        btn.disabled = false;
        btn.textContent = originalText;
    }
}