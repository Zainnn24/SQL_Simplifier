package sqlsimplifier.calcite;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.apache.calcite.DataContexts;
import org.apache.calcite.jdbc.JavaTypeFactoryImpl;
import org.apache.calcite.plan.RelOptPredicateList;
import org.apache.calcite.rel.type.RelDataType;
import org.apache.calcite.rex.RexBuilder;
import org.apache.calcite.rex.RexCall;
import org.apache.calcite.rex.RexExecutorImpl;
import org.apache.calcite.rex.RexInputRef;
import org.apache.calcite.rex.RexLiteral;
import org.apache.calcite.rex.RexNode;
import org.apache.calcite.rex.RexSimplify;
import org.apache.calcite.rex.RexUtil;
import org.apache.calcite.sql.SqlOperator;
import org.apache.calcite.sql.fun.SqlStdOperatorTable;
import org.apache.calcite.sql.type.SqlTypeName;

/** Entry point for the Calcite process used by the Python adapter. */
public final class CalciteWorker {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final JavaTypeFactoryImpl TYPES = new JavaTypeFactoryImpl();
    private static final RexBuilder REX = new RexBuilder(TYPES);
    private static final RexExecutorImpl EXECUTOR = new RexExecutorImpl(DataContexts.EMPTY);
    private static final RelDataType BIGINT =
        TYPES.createTypeWithNullability(TYPES.createSqlType(SqlTypeName.BIGINT), false);
    private static final Map<String, SqlOperator> OPERATORS = Map.of(
        "eq", SqlStdOperatorTable.EQUALS, "ne", SqlStdOperatorTable.NOT_EQUALS,
        "lt", SqlStdOperatorTable.LESS_THAN, "le", SqlStdOperatorTable.LESS_THAN_OR_EQUAL,
        "gt", SqlStdOperatorTable.GREATER_THAN, "ge", SqlStdOperatorTable.GREATER_THAN_OR_EQUAL,
        "and", SqlStdOperatorTable.AND, "or", SqlStdOperatorTable.OR, "not", SqlStdOperatorTable.NOT
    );

    public static void main(String[] args) throws IOException {
        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        var output = new PrintWriter(System.out, true, StandardCharsets.UTF_8);
        ObjectNode ready = JSON.createObjectNode();
        ready.put("ready", true);
        ready.put("java_version", System.getProperty("java.version"));
        output.println(JSON.writeValueAsString(ready));

        for (String line = input.readLine(); line != null; line = input.readLine()) {
            ObjectNode response;
            try {
                response = rewrite(JSON.readTree(line));
            } catch (IOException | IllegalArgumentException | ArithmeticException error) {
                response = JSON.createObjectNode();
                response.put("error", error.getMessage());
            }
            output.println(JSON.writeValueAsString(response));
        }
    }

    private static ObjectNode rewrite(JsonNode request) {
        int columnCount = request.path("column_count").asInt();
        RexNode predicate = decode(request.path("predicate"), columnCount);
        List<RexNode> checks = new ArrayList<>();
        for (JsonNode check : request.path("checks")) {
            checks.add(decode(check, columnCount));
        }

        ObjectNode response = JSON.createObjectNode();
        if (request.path("apply_rules").asBoolean()) {
            // BIGINT NOT NULL and the supported predicates make CHECKs
            // true on every legal row. Use them as facts about the input.
            var known = RelOptPredicateList.of(REX, checks);
            var simplifier = new RexSimplify(REX, known, EXECUTOR);
            predicate = simplifier.simplifyUnknownAsFalse(predicate);
            // SEARCH is Calcite's internal range representation. Expand it
            // back into comparisons before returning the filter to Python.
            predicate = RexUtil.expandSearch(REX, null, predicate);
        } else {
            ArrayNode roundTripChecks = response.putArray("checks");
            for (RexNode check : checks) {
                roundTripChecks.add(encode(check));
            }
        }
        response.set("predicate", encode(predicate));
        return response;
    }

    private static RexNode decode(JsonNode node, int columnCount) {
        String operator = node.path(0).asText();
        return switch (operator) {
            case "column" -> {
                int index = node.path(1).asInt(-1);
                if (index < 0 || index >= columnCount) {
                    throw new IllegalArgumentException("Invalid Calcite input column " + index);
                }
                yield REX.makeInputRef(BIGINT, index);
            }
            case "integer" -> REX.makeBigintLiteral(BigDecimal.valueOf(
                Long.parseLong(node.path(1).asText())
            ));
            case "boolean" -> REX.makeLiteral(node.path(1).asBoolean());
            default -> {
                SqlOperator sqlOperator = OPERATORS.get(operator);
                if (sqlOperator == null) {
                    throw new IllegalArgumentException("Unsupported Calcite input operator " + operator);
                }
                List<RexNode> operands = new ArrayList<>();
                for (int i = 1; i < node.size(); i++) {
                    operands.add(decode(node.get(i), columnCount));
                }
                yield REX.makeCall(sqlOperator, operands);
            }
        };
    }

    private static ArrayNode encode(RexNode node) {
        ArrayNode result = JSON.createArrayNode();
        if (node instanceof RexInputRef ref) {
            return result.add("column").add(ref.getIndex());
        }
        if (node instanceof RexLiteral literal) {
            if (literal.getTypeName() == SqlTypeName.BOOLEAN && !literal.isNull()) {
                return result.add("boolean").add(literal.isAlwaysTrue());
            }
            BigDecimal number = literal.getValueAs(BigDecimal.class);
            if (number != null) {
                return result.add("integer").add(number.toBigIntegerExact().toString());
            }
        }
        if (!(node instanceof RexCall call)) {
            throw new IllegalArgumentException("Unsupported Calcite output " + node);
        }
        if (call.getKind() == org.apache.calcite.sql.SqlKind.IS_NULL
            || call.getKind() == org.apache.calcite.sql.SqlKind.IS_NOT_NULL) {
            if (!call.getOperands().get(0).getType().isNullable()) {
                // Range expansion may emit a null test on a non-null input.
                return result.add("boolean").add(
                    call.getKind() == org.apache.calcite.sql.SqlKind.IS_NOT_NULL
                );
            }
        }
        String operator = switch (call.getKind()) {
            case EQUALS -> "eq";
            case NOT_EQUALS -> "ne";
            case LESS_THAN -> "lt";
            case LESS_THAN_OR_EQUAL -> "le";
            case GREATER_THAN -> "gt";
            case GREATER_THAN_OR_EQUAL -> "ge";
            case AND -> "and";
            case OR -> "or";
            case NOT -> "not";
            default -> throw new IllegalArgumentException("Unsupported Calcite output " + call);
        };
        result.add(operator);
        for (RexNode operand : call.getOperands()) {
            result.add(encode(operand));
        }
        return result;
    }
}
