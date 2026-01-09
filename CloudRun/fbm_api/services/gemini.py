import json
import logging
from typing import List, Optional, Union

import vertexai
from tenacity import RetryError, retry, stop_after_attempt, wait_exponential
from vertexai.generative_models import (
    GenerationConfig,
    GenerativeModel,
    HarmBlockThreshold,
    HarmCategory,
    Part,
)

from config import get_settings

settings = get_settings()

# Set up logging
logging.basicConfig(level=logging.INFO)


class GeminiStructuredClient:
    """
    A client for interfacing with Gemini language models to
    extract entities from text and multimodal content.
    """

    DEFAULT_SAFETY_CONFIG = {
        HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
        HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
        HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
        HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
    }

    def __init__(
        self,
        vertex_project_id: str,
        vertex_location: str,
        model_name: str = "gemini-1.5-pro-002",
    ):
        """
        Initializes the GeminiClient with a specified model.

        Args:
            model_name: The name of the Gemini model to use.
                        Must be one of VALID_GEMINI_MODELS.
        """
        # Initialize Vertex AI
        vertexai.init(project=vertex_project_id, location=vertex_location)

        if model_name not in settings.VALID_GEMINI_MODELS:
            raise ValueError(
                f"Invalid model name. Valid models are {settings.VALID_GEMINI_MODELS}"
            )

        self.model = GenerativeModel(model_name)
        logging.info(f"Using model: {model_name}")

    def _validate_config(self, generation_config: dict):
        """
        Validates that the generation configuration contains required keys.

        Args:
            generation_config: The generation configuration dictionary.

        Raises:
            KeyError: If required keys are missing in the generation_config.
        """
        required_keys = [
            "system_instructions",
            "response_mime_type",
            "response_schema",
            "input_prefix",
        ]
        for key in required_keys:
            if key not in generation_config:
                raise KeyError(f"Missing key '{key}' in generation configuration.")

    def _build_prompt(
        self,
        input_text: Optional[str],
        generation_config: dict,
        include_examples: bool = True,
    ) -> str:
        """
        Builds the prompt for prediction.

        Args:
            input_text: The text from which to predict on
            generation_config: A dictionary containing the system instructions and examples.
            include_examples: Whether to include examples in the prompt.

        Returns:
            The constructed prompt string.
        """
        prompt = f"{generation_config['system_instructions']}\n"

        examples = generation_config.get("examples", [])
        if examples and include_examples:
            structured_examples = "\n\n".join(
                [f'Input={e["input"]}\nOutput={e["output"]}' for e in examples]
            )
            prompt += f"\nExamples:\n{structured_examples}\n"

        if input_text and input_text.strip():
            prefix = generation_config["input_prefix"]
            prompt += f"\n{prefix}:\n{input_text}\n"

        logging.debug(f"Generated prompt: {prompt}")
        return prompt

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=5, min=4, max=90),
    )
    def _make_prediction(
        self, contents: Union[str, List], generation_config: GenerationConfig
    ) -> dict:
        """
        Makes a prediction using the Gemini model.

        Args:
            contents: The content to use for prediction (string or list of parts).
            generation_config: Optional generation configuration.

        Returns:
            The prediction response.

        Raises:
            Exception: If the prediction fails.
        """
        return self.model.generate_content(
            contents,
            generation_config=generation_config,
            safety_settings=self.DEFAULT_SAFETY_CONFIG,
        )

    def text_predict(
        self, input_text: str, generation_config: dict, include_examples: bool = True
    ) -> dict:
        """
        Performs text prediction on the given input text.

        Args:
            input_text: The text to perform prediction on.
            prediction_config: Configuration for the prediction.

        Returns:
            A dictionary containing the prediction results.
        """
        self._validate_config(generation_config)
        prompt = self._build_prompt(input_text, generation_config, include_examples)
        generation_config = GenerationConfig(
            response_mime_type=generation_config["response_mime_type"],
            response_schema=generation_config["response_schema"],
        )

        try:
            response = self._make_prediction(prompt, generation_config)
            return json.loads(response.text)
        except json.JSONDecodeError as e:
            logging.error(f"Failed to decode JSON response: {e}")
            raise
        except Exception as e:
            logging.error(f"Error during text prediction: {e}")
            raise

    def multimodal_predict(
        self,
        gcs_uri: str,
        generation_config: dict,
        mime_type: str = "application/pdf",
        include_examples: bool = False,
    ) -> dict:
        """
        Performs multimodal prediction on a file at the given GCS URI.

        Args:
            gcs_uri: The GCS URI of the file.
            generation_config: Configuration for the prediction.
            mime_type: The MIME type of the file. Defaults to "application/pdf".

        Returns:
            A dictionary containing the prediction results.
        """
        self._validate_config(generation_config)
        prompt = self._build_prompt(
            None, generation_config, include_examples=include_examples
        )
        generation_config = GenerationConfig(
            response_mime_type=generation_config["response_mime_type"],
            response_schema=generation_config["response_schema"],
        )

        file_part = Part.from_uri(uri=gcs_uri, mime_type=mime_type)

        try:
            response = self._make_prediction([file_part, prompt], generation_config)
            # return json.loads(response.text)

            # check if response is valid before parsing
            if not response or not hasattr(response, "text"):
                logging.error("Empty or missing response text.")
                return {"error": "No response from model."}

            response_data = json.loads(response.text)

            return response_data

        except json.JSONDecodeError as e:
            logging.error(f"Failed to decode JSON response: {e}")
            raise
        except Exception as e:
            logging.error(f"Error during multimodal prediction: {e}")
            raise
