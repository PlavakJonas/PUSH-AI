from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Sequence


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def _sigmoid(value: float) -> float:
    if value >= 0:
        scale = math.exp(-value)
        return 1.0 / (1.0 + scale)
    scale = math.exp(value)
    return scale / (1.0 + scale)


def _relu(value: float) -> float:
    return value if value > 0.0 else 0.0


def _seed_from_text(value: str) -> int:
    seed = 17
    for character in value:
        seed = ((seed * 131) + ord(character)) & 0xFFFFFFFF
    return seed


@dataclass
class TinyStrategyNetwork:
    input_size: int
    hidden_size: int
    learning_rate: float
    hidden_weights: list[list[float]]
    hidden_bias: list[float]
    output_weights: list[float]
    output_bias: float
    training_steps: int = 0
    last_prediction: float = 0.5
    last_loss: float = 0.0

    @classmethod
    def seeded(
        cls,
        *,
        input_size: int,
        hidden_size: int = 8,
        learning_rate: float = 0.02,
        seed_source: str = "push-ai",
    ) -> "TinyStrategyNetwork":
        rng = random.Random(_seed_from_text(seed_source))
        hidden_weights = [
            [rng.uniform(-0.22, 0.22) for _ in range(input_size)]
            for _ in range(hidden_size)
        ]
        hidden_bias = [rng.uniform(-0.04, 0.04) for _ in range(hidden_size)]
        output_weights = [rng.uniform(-0.22, 0.22) for _ in range(hidden_size)]
        output_bias = rng.uniform(-0.03, 0.03)
        return cls(
            input_size=input_size,
            hidden_size=hidden_size,
            learning_rate=learning_rate,
            hidden_weights=hidden_weights,
            hidden_bias=hidden_bias,
            output_weights=output_weights,
            output_bias=output_bias,
        )

    @classmethod
    def from_payload(
        cls,
        payload: dict[str, Any] | None,
        *,
        fallback: "TinyStrategyNetwork",
    ) -> "TinyStrategyNetwork":
        if not payload:
            return fallback
        input_size = int(payload.get("input_size", fallback.input_size))
        hidden_size = int(payload.get("hidden_size", fallback.hidden_size))
        hidden_weights = payload.get("hidden_weights")
        hidden_bias = payload.get("hidden_bias")
        output_weights = payload.get("output_weights")
        if (
            input_size != fallback.input_size
            or hidden_size != fallback.hidden_size
            or not isinstance(hidden_weights, list)
            or len(hidden_weights) != hidden_size
            or not isinstance(hidden_bias, list)
            or len(hidden_bias) != hidden_size
            or not isinstance(output_weights, list)
            or len(output_weights) != hidden_size
        ):
            return fallback
        return cls(
            input_size=input_size,
            hidden_size=hidden_size,
            learning_rate=float(payload.get("learning_rate", fallback.learning_rate)),
            hidden_weights=[
                [float(value) for value in row[:input_size]]
                for row in hidden_weights
            ],
            hidden_bias=[float(value) for value in hidden_bias[:hidden_size]],
            output_weights=[float(value) for value in output_weights[:hidden_size]],
            output_bias=float(payload.get("output_bias", fallback.output_bias)),
            training_steps=int(payload.get("training_steps", 0)),
            last_prediction=float(payload.get("last_prediction", 0.5)),
            last_loss=float(payload.get("last_loss", 0.0)),
        )

    def set_learning_rate(self, learning_rate: float) -> None:
        self.learning_rate = learning_rate

    def predict(self, features: Sequence[float]) -> float:
        _, _, prediction = self._forward(features)
        self.last_prediction = round(prediction, 4)
        return prediction

    def train(self, features: Sequence[float], target: float) -> dict[str, float]:
        hidden_linear, hidden_activation, prediction = self._forward(features)
        clipped_target = _clamp(float(target), 0.0, 1.0)
        error = prediction - clipped_target
        loss = -(
            clipped_target * math.log(max(prediction, 1e-6))
            + (1.0 - clipped_target) * math.log(max(1.0 - prediction, 1e-6))
        )

        output_gradient = max(min(error, 1.5), -1.5)
        previous_output_weights = list(self.output_weights)

        for index, activation in enumerate(hidden_activation):
            self.output_weights[index] -= self.learning_rate * output_gradient * activation
        self.output_bias -= self.learning_rate * output_gradient

        for hidden_index in range(self.hidden_size):
            relu_gradient = 1.0 if hidden_linear[hidden_index] > 0.0 else 0.0
            hidden_gradient = output_gradient * previous_output_weights[hidden_index] * relu_gradient
            hidden_gradient = max(min(hidden_gradient, 1.5), -1.5)
            for feature_index, feature_value in enumerate(features[: self.input_size]):
                self.hidden_weights[hidden_index][feature_index] -= self.learning_rate * hidden_gradient * float(feature_value)
            self.hidden_bias[hidden_index] -= self.learning_rate * hidden_gradient

        self.training_steps += 1
        self.last_prediction = round(prediction, 4)
        self.last_loss = round(loss, 4)
        return {
            "prediction": round(prediction, 4),
            "loss": round(loss, 4),
            "target": round(clipped_target, 4),
        }

    def to_payload(self) -> dict[str, Any]:
        return {
            "input_size": self.input_size,
            "hidden_size": self.hidden_size,
            "learning_rate": round(self.learning_rate, 6),
            "hidden_weights": [[round(value, 8) for value in row] for row in self.hidden_weights],
            "hidden_bias": [round(value, 8) for value in self.hidden_bias],
            "output_weights": [round(value, 8) for value in self.output_weights],
            "output_bias": round(self.output_bias, 8),
            "training_steps": self.training_steps,
            "last_prediction": round(self.last_prediction, 4),
            "last_loss": round(self.last_loss, 4),
        }

    def summary(self) -> dict[str, float | int]:
        return {
            "training_steps": self.training_steps,
            "last_prediction": round(self.last_prediction, 4),
            "last_loss": round(self.last_loss, 4),
            "learning_rate": round(self.learning_rate, 6),
            "hidden_size": self.hidden_size,
            "input_size": self.input_size,
        }

    def _forward(self, features: Sequence[float]) -> tuple[list[float], list[float], float]:
        feature_vector = [float(value) for value in features[: self.input_size]]
        if len(feature_vector) < self.input_size:
            feature_vector.extend([0.0] * (self.input_size - len(feature_vector)))

        hidden_linear: list[float] = []
        hidden_activation: list[float] = []
        for row, bias in zip(self.hidden_weights, self.hidden_bias):
            linear = sum(weight * value for weight, value in zip(row, feature_vector)) + bias
            hidden_linear.append(linear)
            hidden_activation.append(_relu(linear))

        output_linear = sum(weight * value for weight, value in zip(self.output_weights, hidden_activation)) + self.output_bias
        prediction = _clamp(_sigmoid(output_linear), 0.02, 0.98)
        return hidden_linear, hidden_activation, prediction
