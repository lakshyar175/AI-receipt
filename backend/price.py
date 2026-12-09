# Pricing in USD per million tokens
# Source: Official GitHub Copilot pricing

MODEL_RATES = {
    "gpt-5.4-nano": {
        "input": 0.20,
        "output": 1.25,
        "cached": 0.02
    },
    "gpt-5.3-codex": {
        "input": 1.75,
        "output": 14.00,
        "cached": 0.175
    },
    "gpt-6-luna": {
        "input": 0.10,
        "output": 0.50,
        "cached": 0.01,
        "write": 0.125
    },
    "gpt-6-sol": {
        "input": 2.00,
        "output": 10.00,
        "cached": 0.20,
        "write": 2.50
    },
    "gpt-6.2-astra": {
        "input": 8.00,
        "output": 40.00,
        "cached": 0.40,
        "write": 10.00
    },
    "claude-haiku-4.5": {
        "input": 1.00,
        "output": 5.00,
        "cached": 0.10,
        "write": 1.25
    },
    "claude-sonnet-4.6": {
        "input": 3.00,
        "output": 15.00,
        "cached": 0.30,
        "write": 3.75
    },
    "claude-opus-5.5": {
        "input": 4.00,
        "output": 20.00,
        "cached": 0.20,
        "write": 5.00
    },
    "gemini-3.8-flash": {
        "input": 0.75,
        "output": 3.75,
        "cached": 0.075
    },
    "gemini-4-hydrogen": {
        "input": 1.50,
        "output": 7.50,
        "cached": 0.075
    },
    "mai-code-2-flash": {
    "input": 0.05,
    "output": 0.25,
    "cached": 0.005
    }
}

# Research-based environmental assumptions
ENERGY_PER_MILLION_TOKENS = 0.3875
CARBON_PER_KWH = 0.458