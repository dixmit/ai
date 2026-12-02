from odoo.orm.decorators import attrsetter


def _resolve(value, tool):
    return value(tool) if callable(value) else value


def aitool(input_schema, output_schema, required_inputs=None):
    """Declare a method as an AI tool.

    ``input_schema`` and ``output_schema`` are the properties of the JSON schema of
    the arguments and of the answer, and ``required_inputs`` the names of the
    arguments the call needs. Any of the three can be a function of the tool (the
    ``ai.tool`` record), so that a tool with settings tells what it takes from
    them: the fields it may use, the values a field accepts...
    """
    if not any(callable(v) for v in (input_schema, output_schema, required_inputs)):
        input_value = {
            "type": "object",
            "properties": input_schema,
            "required": required_inputs or [],
        }
        output_value = {"type": "object", "properties": output_schema}
    else:

        def input_value(tool):
            return {
                "type": "object",
                "properties": _resolve(input_schema, tool),
                "required": _resolve(required_inputs, tool) or [],
            }

        def output_value(tool):
            return {"type": "object", "properties": _resolve(output_schema, tool)}

    return attrsetter(
        "_ai_tool",
        {"input_schema": input_value, "output_schema": output_value},
    )
