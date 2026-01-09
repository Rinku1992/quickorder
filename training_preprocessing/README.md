# Training Preprocessing

This directory contains scripts and utilities for preparing training data for DocAI models.

## Files

### `batch_excel_to_image.py`
**Purpose**: Convert Excel files to PDFs for DocAI model training

**Usage**: 
- Processes Excel files from specific customer directories
- Converts Excel files to JPG images first, then to PDFs
- Outputs training-ready PDFs for DocAI model training

**Input Directories**:
- `Phase 2 QOE - 20250605/Cali Acoustics`
- `Phase 2 QOE - 20250605/Total Building System`

**Output Directories**:
- `excel_training_data/` - JPG images
- `excel_training_pdfs/` - Final PDFs for training

**When to Use**:
- One-time process to prepare training data
- Before training a new DocAI model for Excel-based Purchase Orders
- Not used in the live processing pipeline

## Workflow

1. **Data Collection**: Excel files from customer directories
2. **Conversion**: Excel → JPG → PDF
3. **Training**: Use generated PDFs to train DocAI model
4. **Deployment**: Deploy trained model to production

## Dependencies

- `matplotlib`
- `openpyxl`
- `Pillow`
- `reportlab`
- `google-cloud-storage`

## Running the Script

```bash
cd training_preprocessing
python batch_excel_to_image.py
```

## Notes

- This is a standalone script for training data preparation
- The live pipeline uses `utils/excel_converter.py` for real-time processing
- Keep this directory separate from the main pipeline code 