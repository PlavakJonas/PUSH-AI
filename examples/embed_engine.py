from push_ai import RouletteEngine


def main() -> None:
    engine = RouletteEngine(name="PUSH AI")
    engine.seed([32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36])

    report = engine.analyze_current(minimum_confidence=0.0)
    for recommendation in report.recommendations:
        print(
            recommendation.strategy,
            recommendation.label,
            recommendation.confidence,
            recommendation.members,
        )


if __name__ == "__main__":
    main()

