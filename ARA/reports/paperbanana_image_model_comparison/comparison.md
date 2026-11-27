# PaperBanana Image Model Comparison

- Main model: `gemini-3.1-pro-preview`
- Judge model: `gpt-4.1-mini`
- Models: `gpt-image-2, gemini-3.1-flash-image-preview`

## Summary

| Model | Generated | Text issues | Mean overall | Mean publication readiness | Mean generation seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| `gpt-image-2` | 0 | 0 | 0.00 | 0.00 | n/a |
| `gemini-3.1-flash-image-preview` | 2 | 0 | 8.50 | 8.50 | n/a |

Winner by mean overall score: `gemini-3.1-flash-image-preview`

## Runs

| Case | Model | Image | Text audit | Overall | Readiness | Seconds |
| --- | --- | --- | --- | ---: | ---: | ---: |
| `scientific_agent_architecture` | `gpt-image-2` | `reports/paperbanana_image_model_comparison/images/scientific_agent_architecture__gpt_image_2.png` | `n/a` | 0.0 | 0.0 | n/a |
| `openml_calibration_experiment` | `gpt-image-2` | `reports/paperbanana_image_model_comparison/images/openml_calibration_experiment__gpt_image_2.png` | `n/a` | 0.0 | 0.0 | n/a |
| `scientific_agent_architecture` | `gemini-3.1-flash-image-preview` | `reports/paperbanana_image_model_comparison/images/scientific_agent_architecture__gemini_3_1_flash_image_preview.png` | `clean` | 8.0 | 8.0 | n/a |
| `openml_calibration_experiment` | `gemini-3.1-flash-image-preview` | `reports/paperbanana_image_model_comparison/images/openml_calibration_experiment__gemini_3_1_flash_image_preview.png` | `clean` | 9.0 | 9.0 | n/a |

## Notes

- `scientific_agent_architecture` / `gpt-image-2` unavailable: Error code: 403 - {'error': {'message': 'Your organization must be verified to use the model `gpt-image-2`. Please go to: https://platform.openai.com/settings/organization/general and click on Verify Organization. If you just verified, it can take up to 15 minutes for access to propagate.', 'type': 'invalid_request_error', 'param': None, 'code': None}}
- `openml_calibration_experiment` / `gpt-image-2` unavailable: Error code: 403 - {'error': {'message': 'Your organization must be verified to use the model `gpt-image-2`. Please go to: https://platform.openai.com/settings/organization/general and click on Verify Organization. If you just verified, it can take up to 15 minutes for access to propagate.', 'type': 'invalid_request_error', 'param': None, 'code': None}}
- `scientific_agent_architecture` / `gemini-3.1-flash-image-preview`: The diagram accurately represents the system architecture with all five core modules clearly labeled and visually distinct. Data flow is shown with arrows including feedback loops labeled 'Reject' and 'Revise,' which clarifies the iterative nature of the process. Audit checkpoints, such as the magnifying glass icons on the arrows, are indicated but might benefit from a brief legend. Labels are short, correctly spelled, and not split, satisfying legibility and clarity requirements. The final paper output is distinctly noted. The diagram is visually polished with color coding and appropriate icons, enhancing comprehension. Minor improvements could include more explicit indication of data flow direction on all arrows and slightly larger or more contrasting text for improved legibility in smaller print.
- `openml_calibration_experiment` / `gemini-3.1-flash-image-preview`: The diagram accurately covers all key experimental steps: dataset splitting, model fitting, calibration methods, threshold sweep, metrics evaluation, paired statistical tests, and reporting, matching the source context well. Text is mostly legible with clear fonts and sufficient size, though minor improvements could be made in padding and spacing to boost clarity. The layout logically flows left to right with well-delineated sections and consistent iconography. Visual style is clean and professional but could be improved with minor refinements in spacing and consistency. The caption perfectly aligns with the content presented. No notable blocking issues found.
