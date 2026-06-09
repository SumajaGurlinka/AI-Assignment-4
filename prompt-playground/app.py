from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from dotenv import load_dotenv
from openai import OpenAI
import json
import os
from datetime import datetime

load_dotenv()
app = Flask(__name__)

CORS(app, resources={
    r"/*": {
        "origins": ["http://127.0.0.1:5000", "http://localhost:5000"],
        "methods": ["GET", "POST", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type"]
    }
})

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env or your environment.")

client = OpenAI(api_key=api_key)

PROMPTS_FILE = "prompts.json"


def load_prompts():
    if os.path.exists(PROMPTS_FILE):
        with open(PROMPTS_FILE, "r") as f:
            return json.load(f)
    return []


def save_prompts_to_file(prompts):
    with open(PROMPTS_FILE, "w") as f:
        json.dump(prompts, f, indent=2)


def debug_prompt(prompt, output):
    """Analyze prompt and output to find issues."""
    issues = []

    # Check prompt issues
    if len(prompt) < 20:
        issues.append("⚠️ Prompt is too short — add more context and instructions.")
    if "you are" not in prompt.lower() and "act as" not in prompt.lower():
        issues.append("⚠️ No role defined — try adding 'You are a ...' at the start.")
    if "format" not in prompt.lower() and "structure" not in prompt.lower():
        issues.append("💡 No output format specified — consider adding format instructions.")
    if len(prompt.split(".")) < 2:
        issues.append("💡 Only one instruction — try breaking into multiple clear instructions.")
    if "example" not in prompt.lower() and "for example" not in prompt.lower():
        issues.append("💡 No examples given — adding examples improves output quality.")

    # Check output issues
    if len(output.split()) < 20:
        issues.append("⚠️ Output is very short — prompt may need more detail.")
    if "sorry" in output.lower() or "cannot" in output.lower():
        issues.append("⚠️ AI refused or apologized — prompt may be unclear or restricted.")

    if not issues:
        issues.append("✅ Prompt looks good! No major issues found.")

    return issues


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/run-prompt", methods=["POST", "OPTIONS"])
def run_prompt():
    if request.method == "OPTIONS":
        return "", 200

    data = request.json
    prompt = data.get("prompt", "")
    test_input = data.get("test_input", "")

    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400

    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": test_input if test_input else "Hello, please respond based on your instructions."}
            ],
            max_tokens=600,
            temperature=0.7
        )
        output = response.choices[0].message.content
        debug_issues = debug_prompt(prompt, output)

        return jsonify({
            "output": output,
            "word_count": len(output.split()),
            "char_count": len(output),
            "debug_issues": debug_issues
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/compare-prompts", methods=["POST", "OPTIONS"])
def compare_prompts():
    if request.method == "OPTIONS":
        return "", 200

    data = request.json
    prompts = data.get("prompts", [])
    test_input = data.get("test_input", "")

    if len(prompts) < 2:
        return jsonify({"error": "At least 2 prompts required for comparison"}), 400

    results = []
    for item in prompts:
        try:
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": item["prompt"]},
                    {"role": "user", "content": test_input if test_input else "Hello"}
                ],
                max_tokens=600,
                temperature=0.7
            )
            output = response.choices[0].message.content
            debug_issues = debug_prompt(item["prompt"], output)
            results.append({
                "version": item["version"],
                "label": item.get("label", item["version"]),
                "prompt": item["prompt"],
                "output": output,
                "word_count": len(output.split()),
                "char_count": len(output),
                "debug_issues": debug_issues,
                "rating": item.get("rating", 0)
            })
        except Exception as e:
            results.append({
                "version": item["version"],
                "label": item.get("label", item["version"]),
                "prompt": item["prompt"],
                "output": f"Error: {str(e)}",
                "word_count": 0,
                "char_count": 0,
                "debug_issues": ["❌ Error running prompt"],
                "rating": 0
            })

    return jsonify({"results": results})


@app.route("/save-prompt", methods=["POST", "OPTIONS"])
def save_prompt():
    if request.method == "OPTIONS":
        return "", 200

    data = request.json
    prompt = data.get("prompt", "")
    label = data.get("label", "")
    rating = data.get("rating", 0)
    output = data.get("output", "")

    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400

    prompts = load_prompts()
    version_number = len(prompts) + 1

    new_prompt = {
        "id": version_number,
        "version": f"v{version_number}",
        "label": label if label else f"Version {version_number}",
        "prompt": prompt,
        "output": output,
        "rating": rating,
        "word_count": len(output.split()) if output else 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }

    prompts.append(new_prompt)
    save_prompts_to_file(prompts)

    return jsonify({"message": "Prompt saved!", "prompt": new_prompt})


@app.route("/get-prompts", methods=["GET"])
def get_prompts():
    prompts = load_prompts()
    return jsonify({"prompts": prompts})


@app.route("/rate-prompt", methods=["POST", "OPTIONS"])
def rate_prompt():
    if request.method == "OPTIONS":
        return "", 200

    data = request.json
    version_id = data.get("id")
    rating = data.get("rating", 0)

    prompts = load_prompts()
    for p in prompts:
        if p["id"] == version_id:
            p["rating"] = rating
            break

    save_prompts_to_file(prompts)
    return jsonify({"message": "Rating updated!"})


@app.route("/delete-prompt/<int:version_id>", methods=["DELETE", "OPTIONS"])
def delete_prompt(version_id):
    if request.method == "OPTIONS":
        return "", 200

    prompts = load_prompts()
    prompts = [p for p in prompts if p["id"] != version_id]
    save_prompts_to_file(prompts)
    return jsonify({"message": "Prompt deleted!"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)