import os
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

os.makedirs('figures', exist_ok=True)

# Color palette
colors = {
    'blue_fill': '#D6EAF8',
    'blue_border': '#5DADE2',
    'green_fill': '#D5F5E3',
    'green_border': '#52BE80',
    'orange_fill': '#FDEBD0',
    'orange_border': '#F8B229',
    'gray_fill': '#F2F3F4',
    'gray_border': '#ABB2B9',
    'purple_fill': '#E8DAEF',
    'purple_border': '#9B59B6',
}

def create_block(ax, x, y, width, height, text, fill_color, border_color, fontsize=11):
    """Create a rounded rectangle block with text"""
    box = FancyBboxPatch(
        (x - width/2, y - height/2), width, height,
        boxstyle="round,pad=0.05",
        facecolor=fill_color,
        edgecolor=border_color,
        linewidth=2
    )
    ax.add_patch(box)
    ax.text(x, y, text, ha='center', va='center', fontsize=fontsize, 
            fontweight='bold', wrap=True)

def create_arrow(ax, x1, y1, x2, y2, label='', color='#34495E'):
    """Create an arrow between two points"""
    arrow = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle='->,head_width=0.4,head_length=0.8',
        color=color,
        linewidth=2,
        zorder=0
    )
    ax.add_patch(arrow)
    if label:
        mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
        ax.text(mid_x, mid_y, label, ha='center', va='bottom', 
                fontsize=9, style='italic', color=color)

# Figure 1: System Architecture
fig1, ax1 = plt.subplots(figsize=(12, 8))
ax1.set_xlim(0, 10)
ax1.set_ylim(0, 10)
ax1.axis('off')

# Title
ax1.text(5, 9.5, 'Compressed Chain-of-Thought Method Architecture', 
         ha='center', fontsize=14, fontweight='bold')

# Layer 1: Input
create_block(ax1, 5, 8, 2.5, 0.8, 'Input Question\n(Reasoning Problem)', 
             colors['gray_fill'], colors['gray_border'])

# Layer 2: Format Design Variants (3 blocks)
create_block(ax1, 2, 6.5, 2.2, 1, 'Direct Format\nNo intermediate steps\nImmediate answer', 
             colors['blue_fill'], colors['blue_border'], 10)
create_block(ax1, 5, 6.5, 2.2, 1, 'Verbose CoT\nFull sentences\n"Let\'s think step by step"', 
             colors['blue_fill'], colors['blue_border'], 10)
create_block(ax1, 8, 6.5, 2.2, 1, 'Compressed CoT\nNumbered steps\nAction-result pairs', 
             colors['blue_fill'], colors['blue_border'], 10)

# Layer 3: Additional Compression Variants (3 blocks)
create_block(ax1, 2, 4.8, 2.2, 1, 'Symbolic CoT\nMathematical notation\nMinimal tokens', 
             colors['green_fill'], colors['green_border'], 10)
create_block(ax1, 5, 4.8, 2.2, 1, 'Hybrid CoT\nMixed format\nBalanced compression', 
             colors['green_fill'], colors['green_border'], 10)
create_block(ax1, 8, 4.8, 2.2, 1, 'Ultra-Compressed\nMaximum reduction\nSymbolic structure', 
             colors['green_fill'], colors['green_border'], 10)

# Layer 4: Processing
create_block(ax1, 5, 3, 3, 0.9, 'Few-Shot Prompt Construction\n(3 examples + test question)', 
             colors['purple_fill'], colors['purple_border'])

# Layer 5: Model Evaluation
create_block(ax1, 5, 1.5, 3.5, 0.9, 'Small LM Inference\n(GPT2, Pythia-160M, Pythia-410M)', 
             colors['orange_fill'], colors['orange_border'])

# Layer 6: Output
create_block(ax1, 5, 0.3, 2.5, 0.6, 'Answer + Reasoning Trace', 
             colors['gray_fill'], colors['gray_border'])

# Arrows
create_arrow(ax1, 5, 7.6, 2, 7.0)
create_arrow(ax1, 5, 7.6, 5, 7.0)
create_arrow(ax1, 5, 7.6, 8, 7.0)

create_arrow(ax1, 2, 6.0, 2, 5.3)
create_arrow(ax1, 5, 6.0, 5, 5.3)
create_arrow(ax1, 8, 6.0, 8, 5.3)

create_arrow(ax1, 2, 4.3, 3.5, 3.5)
create_arrow(ax1, 5, 4.3, 5, 3.5)
create_arrow(ax1, 8, 4.3, 6.5, 3.5)

create_arrow(ax1, 5, 2.55, 5, 2.0)
create_arrow(ax1, 5, 1.05, 5, 0.6)

plt.savefig('figures/system_architecture.png', dpi=300, bbox_inches='tight', 
            facecolor='white', edgecolor='none')
plt.close()

# Figure 2: Experiment Setup
fig2, ax2 = plt.subplots(figsize=(12, 9))
ax2.set_xlim(0, 10)
ax2.set_ylim(0, 10)
ax2.axis('off')

# Title
ax2.text(5, 9.5, 'Experimental Pipeline', 
         ha='center', fontsize=14, fontweight='bold')

# Layer 1: Models
create_block(ax2, 5, 8.3, 4, 0.8, 'Pre-trained Models (Sub-1B)\nGPT2 (124M) | Pythia-160M | Pythia-410M', 
             colors['blue_fill'], colors['blue_border'])

# Layer 2: Datasets (3 blocks)
create_block(ax2, 2, 6.8, 2.2, 1, 'GSM8K Arithmetic\n500 problems\nLength-filtered', 
             colors['green_fill'], colors['green_border'], 10)
create_block(ax2, 5, 6.8, 2.2, 1, 'Syllogisms\n300 problems\nVerified logic', 
             colors['green_fill'], colors['green_border'], 10)
create_block(ax2, 8, 6.8, 2.2, 1, 'Boolean SAT\n200 problems\n3-5 variables', 
             colors['green_fill'], colors['green_border'], 10)

# Layer 3: Prompt Formats (merged)
create_block(ax2, 5, 5.3, 5, 0.9, 'Six Prompt Format Variants\nDirect | Verbose CoT | C-CoT | Symbolic | Hybrid | Ultra-Compressed', 
             colors['purple_fill'], colors['purple_border'], 10)

# Layer 4: Few-Shot Construction
create_block(ax2, 5, 4, 4.5, 0.8, 'Few-Shot Prompt Assembly\n3 in-context examples + test question', 
             colors['orange_fill'], colors['orange_border'])

# Layer 5: Inference Configuration
create_block(ax2, 5, 2.8, 4.5, 0.8, 'Inference with HuggingFace Transformers\nGreedy decoding (temperature=0.0)', 
             colors['gray_fill'], colors['gray_border'])

# Layer 6: Evaluation Metrics
create_block(ax2, 2.5, 1.3, 2.8, 0.8, 'Accuracy\nCorrect answers', 
             colors['blue_fill'], colors['blue_border'], 10)
create_block(ax2, 5.5, 1.3, 2.8, 0.8, 'Token Efficiency\nPrompt length', 
             colors['blue_fill'], colors['blue_border'], 10)
create_block(ax2, 8, 1.3, 2.2, 0.8, 'Reasoning Quality\nTrace analysis', 
             colors['blue_fill'], colors['blue_border'], 10)

# Layer 7: Analysis
create_block(ax2, 5, 0.3, 3.5, 0.6, 'Statistical Analysis & Results', 
             colors['orange_fill'], colors['orange_border'])

# Arrows
create_arrow(ax2, 5, 7.9, 2, 7.3)
create_arrow(ax2, 5, 7.9, 5, 7.3)
create_arrow(ax2, 5, 7.9, 8, 7.3)

create_arrow(ax2, 2, 6.3, 3.5, 5.8)
create_arrow(ax2, 5, 6.3, 5, 5.8)
create_arrow(ax2, 8, 6.3, 6.5, 5.8)

create_arrow(ax2, 5, 4.85, 5, 4.4)
create_arrow(ax2, 5, 3.6, 5, 3.2)
create_arrow(ax2, 5, 2.4, 5, 2)

create_arrow(ax2, 2.5, 0.9, 4, 0.65)
create_arrow(ax2, 5.5, 0.9, 5.2, 0.65)
create_arrow(ax2, 8, 0.9, 6, 0.55)

# Add annotation boxes
ax2.text(0.3, 8.3, 'Model Selection', fontsize=9, style='italic', color='#34495E')
ax2.text(0.3, 6.8, 'Benchmark Suite\n(1000 problems)', fontsize=9, style='italic', color='#34495E')
ax2.text(0.3, 4.0, 'Prompt Engineering', fontsize=9, style='italic', color='#34495E')
ax2.text(0.3, 1.3, 'Evaluation', fontsize=9, style='italic', color='#34495E')

plt.savefig('figures/experiment_setup.png', dpi=300, bbox_inches='tight', 
            facecolor='white', edgecolor='none')
plt.close()

print("Figures generated successfully:")
print("  - figures/system_architecture.png")
print("  - figures/experiment_setup.png")