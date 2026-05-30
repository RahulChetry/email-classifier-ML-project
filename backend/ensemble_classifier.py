"""
Ensemble Classifier
Combines Traditional ML and GenAI predictions for final classification.
"""


class EnsembleClassifier:
    """
    Combines Traditional ML and GenAI predictions using a weighted voting strategy.
    Falls back gracefully if one classifier is unavailable.
    """

    # Weight of each model in final decision
    ML_WEIGHT = 0.40
    GENAI_WEIGHT = 0.60

    def combine(self, ml_result: dict, genai_result: dict) -> dict:
        """
        Combine ML and GenAI results into a final ensemble prediction.

        Strategy:
        - If both agree → use combined confidence (high certainty)
        - If they disagree → weighted vote by confidence scores
        - If GenAI unavailable → use ML only
        - If ML unavailable → use GenAI only
        """
        ml_available = ml_result.get('label') not in ('Unknown', 'Error', None)
        genai_available = genai_result.get('label') not in ('Unknown', 'Error', None)

        if not ml_available and not genai_available:
            return {
                'label': 'Unknown',
                'confidence': 0.0,
                'agreement': False,
                'ensemble_method': 'none',
                'reasoning': 'Both classifiers unavailable.'
            }

        if not genai_available:
            return {**ml_result, 'ensemble_method': 'ml_only', 'agreement': None}

        if not ml_available:
            return {**genai_result, 'ensemble_method': 'genai_only', 'agreement': None}

        # Both available — weighted ensemble
        ml_label = ml_result['label']
        genai_label = genai_result['label']
        agreement = (ml_label == genai_label)

        # Weighted probability for "Important"
        ml_imp_prob = ml_result.get('probabilities', {}).get('Important', 0.5)
        genai_imp_prob = genai_result.get('probabilities', {}).get('Important', 0.5)

        weighted_imp = (self.ML_WEIGHT * ml_imp_prob) + (self.GENAI_WEIGHT * genai_imp_prob)
        weighted_norm = 1.0 - weighted_imp

        if weighted_imp >= 0.5:
            final_label = 'Important'
            final_confidence = weighted_imp
        else:
            final_label = 'Normal'
            final_confidence = weighted_norm

        # Boost confidence if both models agree
        if agreement:
            final_confidence = min(0.99, final_confidence * 1.1)

        return {
            'label': final_label,
            'confidence': round(final_confidence, 4),
            'agreement': agreement,
            'ensemble_method': 'weighted_vote',
            'weighted_important_prob': round(weighted_imp, 4),
            'weighted_normal_prob': round(weighted_norm, 4),
            'ml_label': ml_label,
            'ml_confidence': ml_result.get('confidence', 0),
            'genai_label': genai_label,
            'genai_confidence': genai_result.get('confidence', 0),
        }

    def classify_email(self, email: dict,
                       ml_classifier, genai_classifier) -> dict:
        """
        Full classification pipeline for a single email.
        Returns a unified result with all classifier outputs.
        """
        # Run both classifiers
        ml_result = ml_classifier.predict(email)
        genai_result = genai_classifier.predict(email)

        # Combine
        ensemble = self.combine(ml_result, genai_result)

        return {
            'ml': ml_result,
            'genai': genai_result,
            'ensemble': ensemble,
            # Top-level for easy access
            'final_label': ensemble['label'],
            'final_confidence': ensemble['confidence'],
        }
