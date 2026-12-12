import app.cash.quickjs.QuickJs;
import app.cash.quickjs.QuickJsException;
import java.util.Arrays;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.util.Date;
import java.util.Objects;

/** Ordinary reflection, callback and ownership contracts for the original API. */
public final class NimivueQuickJsExceptions {
  private static int checked;
  public interface Echo { String echo(String value); }
  public interface UnsupportedResult { Date value(); }
  public interface UnsupportedArg { void accept(Date value); }
  public interface UnsupportedArray { Date[] values(Date[] value); }
  public interface Boxed {
    Integer integer(Integer value);
    Double decimal(Double value);
    Boolean truth(Boolean value);
  }
  public interface ArraysApi {
    int[] integers(int[] values);
    double[] doubles(double[] values);
    boolean[] booleans(boolean[] values);
    String[] strings(String[] values);
    Object[] objects(Object[] values);
  }
  public interface ObjectSource { Object[] values(); }
  public interface Nested { String[][] echo(String[][] values); }
  public interface Sum { int sum(int... values); }
  private static void equal(Object expected, Object actual) {
    if (!Objects.equals(expected, actual)) {
      throw new AssertionError("Expected " + expected + "; received " + actual);
    }
    checked++;
  }
  private static void rejects(Class<? extends Throwable> type, String message, Runnable action) {
    try { action.run(); }
    catch (Throwable result) {
      if (!type.isInstance(result) || !result.getMessage().contains(message)) {
        throw new AssertionError("Unexpected failure", result);
      }
      checked++;
      return;
    }
    throw new AssertionError("Expected " + type.getName());
  }
  private static void sameException(Throwable expected, Runnable action) {
    try { action.run(); }
    catch (Throwable actual) {
      if (actual != expected) throw new AssertionError("Callback identity changed", actual);
      checked++;
      return;
    }
    throw new AssertionError("Expected original callback exception");
  }
  private static WeakReference<Throwable> savedCause(QuickJs js, ReferenceQueue<Throwable> queue) {
    IllegalStateException cause = new IllegalStateException("owned-cause");
    WeakReference<Throwable> weak = new WeakReference<>(cause, queue);
    js.set("collectingThrower", Echo.class, value -> { throw cause; });
    js.evaluate("var collectedError; try {collectingThrower.echo('x');} catch(e) {collectedError=e;} delete collectingThrower; void 0;");
    return weak;
  }
  private static boolean collected(WeakReference<Throwable> weak, ReferenceQueue<Throwable> queue) {
    for (int i=0; i<3; i++) {
      System.gc();
      try { if (queue.remove(1000) == weak) return true; }
      catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new AssertionError(e); }
    }
    return false;
  }
  public static void main(String[] args) {
    // Keep all original 52 behavioral assertions unchanged.
    NimivueQuickJsContract.main(args);
    try (QuickJs js = QuickJs.create()) {
      IllegalStateException first = new IllegalStateException("callback-first");
      IllegalArgumentException second = new IllegalArgumentException("callback-second");
      js.set("thrower", Echo.class, value -> { throw value.equals("first") ? first : second; });
      sameException(first, () -> js.evaluate("thrower.echo('first')"));
      equal(42, js.evaluate("6 * 7"));
      js.evaluate("var forward = {echo: function(v) { return thrower.echo(v); }};");
      Echo forward = js.get("forward", Echo.class);
      sameException(second, () -> forward.echo("second"));
      equal("callback-first", first.getMessage());
      // A caught JS error keeps its own Java cause, even across another callback.
      js.evaluate("var savedError; try { thrower.echo('first'); } catch(e) { savedError=e; }");
      sameException(second, () -> js.evaluate("thrower.echo('second')"));
      sameException(first, () -> js.evaluate("throw savedError"));
      equal(42, js.evaluate("21 * 2"));
      equal(7, js.evaluate("try { thrower.echo('first'); } catch(e) { 7; }"));
      rejects(QuickJsException.class, "independent", () -> js.evaluate("throw new Error('independent')"));
      sameException(first, () -> js.evaluate("throw savedError"));
      equal(42, js.evaluate("40 + 2"));
      rejects(QuickJsException.class, "null", () -> js.evaluate("throw null"));
      rejects(QuickJsException.class, "undefined", () -> js.evaluate("throw undefined"));
      rejects(QuickJsException.class, "42", () -> js.evaluate("throw 42"));
      equal(42, js.evaluate("6 * 7"));

      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.set("failed", UnsupportedResult.class, () -> new Date(0)));
      equal("undefined", js.evaluate("typeof failed"));
      js.set("failed", Echo.class, value -> value);
      equal("rebound", js.evaluate("failed.echo('rebound')"));
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.set("failedArg", UnsupportedArg.class, value -> {}));
      equal("undefined", js.evaluate("typeof failedArg"));
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.set("failedArray", UnsupportedArray.class, value -> value));
      equal("undefined", js.evaluate("typeof failedArray"));
      js.evaluate("var unsupported = {value: function() {return null;}, accept: function(v) {}, values: function(v) {return v;}};");
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.get("unsupported", UnsupportedResult.class));
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.get("unsupported", UnsupportedArg.class));
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.get("unsupported", UnsupportedArray.class));
      js.evaluate("var repairable = {}; var notCallable = {echo: 1};");
      rejects(QuickJsException.class, "has no method called echo", () -> js.get("repairable", Echo.class));
      rejects(QuickJsException.class, "not callable", () -> js.get("notCallable", Echo.class));
      js.evaluate("repairable.echo = function(v) {return v;};");
      equal("restored", js.get("repairable", Echo.class).echo("restored"));
      equal(42, js.evaluate("6 * 7"));

      js.set("boxed", Boxed.class, new Boxed() {
        public Integer integer(Integer value) { return value; }
        public Double decimal(Double value) { return value; }
        public Boolean truth(Boolean value) { return value; }
      });
      equal(42, js.evaluate("boxed.integer(42)"));
      equal(1.25, js.evaluate("boxed.decimal(1.25)"));
      equal(true, js.evaluate("boxed.truth(true)"));
      equal(null, js.evaluate("boxed.integer(null)"));
      js.evaluate("var boxedScript = {integer: v=>v, decimal:v=>v, truth:v=>v};");
      Boxed boxed = js.get("boxedScript", Boxed.class);
      equal(42, boxed.integer(42));
      equal(1.25, boxed.decimal(1.25));
      equal(false, boxed.truth(false));
      equal(null, boxed.integer(null));

      ArraysApi identity = new ArraysApi() {
        public int[] integers(int[] v) { return v; }
        public double[] doubles(double[] v) { return v; }
        public boolean[] booleans(boolean[] v) { return v; }
        public String[] strings(String[] v) { return v; }
        public Object[] objects(Object[] v) { return v; }
      };
      js.set("arrays", ArraysApi.class, identity);
      equal("1,2,3", js.evaluate("arrays.integers([1,2,3]).join(',')"));
      equal("1.25,2.5", js.evaluate("arrays.doubles([1.25,2.5]).join(',')"));
      equal("true,false", js.evaluate("arrays.booleans([true,false]).join(',')"));
      equal("日本語,😀", js.evaluate("arrays.strings(['日本語','😀']).join(',')"));
      equal("word,7,true", js.evaluate("arrays.objects(['word',7,true]).join(',')"));
      js.evaluate("var arrayScript = {integers:v=>v, doubles:v=>v, booleans:v=>v, strings:v=>v, objects:v=>v};");
      ArraysApi arrays = js.get("arrayScript", ArraysApi.class);
      equal(true, Arrays.equals(new int[] {1,2,3}, arrays.integers(new int[] {1,2,3})));
      equal(true, Arrays.equals(new double[] {1.25,2.5}, arrays.doubles(new double[] {1.25,2.5})));
      equal(true, Arrays.equals(new boolean[] {true,false}, arrays.booleans(new boolean[] {true,false})));
      equal(true, Arrays.equals(new String[] {"日本語","😀"}, arrays.strings(new String[] {"日本語","😀"})));
      equal(true, Arrays.equals(new Object[] {"word",7,true}, arrays.objects(new Object[] {"word",7,true})));
      equal(null, arrays.strings(null));
      String[] many = new String[96];
      Arrays.fill(many, "frame-lifetime");
      equal(true, Arrays.equals(many, arrays.strings(many)));
      equal(96, js.evaluate("arrays.strings(Array.from({length:96}, ()=>'frame-lifetime')).length"));
      equal(96, ((Object[]) js.evaluate("Array.from({length:96}, ()=>'frame-lifetime')")).length);
      js.evaluate("var throwingValues=[1]; Object.defineProperty(throwingValues, '0', {get:function(){return thrower.echo('first');}}); void 0;");
      sameException(first, () -> js.evaluate("arrays.integers(throwingValues)"));
      equal(42, js.evaluate("6 * 7"));
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> arrays.objects(new Object[] {new Date(0)}));
      equal(42, js.evaluate("6 * 7"));
      js.set("dateSource", ObjectSource.class, () -> new Object[] {new Date(0)});
      rejects(IllegalArgumentException.class, "Unsupported Java type java.util.Date",
          () -> js.evaluate("dateSource.values()"));
      equal(42, js.evaluate("21 * 2"));
      js.set("nested", Nested.class, value -> value);
      equal("a,b,c", js.evaluate("nested.echo([['a','b'],['c']]).flat().join(',')"));
      js.evaluate("var nestedScript = {echo: v=>v};");
      Nested nested = js.get("nestedScript", Nested.class);
      String[][] matrix = {{"a","b"},{"c"}};
      equal(true, Arrays.deepEquals(matrix, nested.echo(matrix)));
      js.set("nativeSum", Sum.class, values -> Arrays.stream(values).sum());
      equal(6, js.evaluate("nativeSum.sum(1,2,3)"));
      js.evaluate("var scriptSum = {sum: function() {return Array.from(arguments).reduce((a,b)=>a+b,0);}};");
      equal(9, js.get("scriptSum", Sum.class).sum(4,5));
      equal(42, js.evaluate("21 * 2"));
      // savedError remains reachable here: close must release its JNI global.
    }
    ReferenceQueue<Throwable> collectedQueue = new ReferenceQueue<>();
    try (QuickJs gc = QuickJs.create()) {
      WeakReference<Throwable> cause = savedCause(gc, collectedQueue);
      System.gc();
      equal(true, cause.get() != null);
      gc.evaluate("collectedError=null; void 0;");
      equal(true, collected(cause, collectedQueue));
    }
    ReferenceQueue<Throwable> closedQueue = new ReferenceQueue<>();
    WeakReference<Throwable> closedCause;
    try (QuickJs gc = QuickJs.create()) { closedCause = savedCause(gc, closedQueue); }
    equal(true, collected(closedCause, closedQueue));
    System.out.println("QUICKJS_JNI_EXCEPTION_CHECKS=" + checked);
  }
}
