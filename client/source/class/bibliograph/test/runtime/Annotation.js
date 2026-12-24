/** Unit tests of {@link bibliograph.annotation} */
@qx.decorator.Class({ name: "bibliograph.test.runtime.Annotation" })
class AnnotationTest extends qx.dev.unit.TestCase {
  static state = bibliograph.declare.state("test", { a: {}, b: {} });
  static points = bibliograph.declare.points("test", ["bar"]);

  "test decorators and tables carry the same information"() {
    const { observe, contributes } = bibliograph.annotation;
    const { state, points } = bibliograph.test.runtime.Annotation;
    class Decorated {
      @bibliograph.annotation.observe(bibliograph.test.runtime.Annotation.state.a, bibliograph.test.runtime.Annotation.state.b)
      show() {}

      @bibliograph.annotation.contributes(bibliograph.test.runtime.Annotation.points.bar)
      @bibliograph.annotation.observe(bibliograph.test.runtime.Annotation.state.a)
      both() {}
    }
    class WithTable {
      static annotations = {
        show: observe(state.a, state.b),
        both: [contributes(points.bar), observe(state.a)]
      };
      show() {}
      both() {}
    }
    const simplify = clazz =>
      bibliograph.annotation.read(clazz).map(({ method, kind, targets }) => `${method} ${kind} ${targets.map(({ id }) => id)}`);
    this.assertArrayEquals(["show observe test.a,test.b", "both contributes test.bar", "both observe test.a"], simplify(Decorated));
    this.assertArrayEquals(simplify(Decorated), simplify(WithTable));
  }

  "test subclasses inherit annotations"() {
    class Base {
      @bibliograph.annotation.observe(bibliograph.test.runtime.Annotation.state.a)
      first() {}

      @bibliograph.annotation.observe(bibliograph.test.runtime.Annotation.state.a)
      second() {}
    }
    class Child extends Base {
      first() {}

      @bibliograph.annotation.observe(bibliograph.test.runtime.Annotation.state.b)
      second() {}
    }
    const read = clazz => bibliograph.annotation.read(clazz).map(({ method, targets }) => `${method} ${targets[0].name}`);
    this.assertArrayEquals(["first a", "second b"], read(Child));
    this.assertArrayEquals(["first a", "second a"], read(Base));
  }

  "test mistakes are found early"() {
    const { observe, handles, read } = bibliograph.annotation;
    const { state } = bibliograph.test.runtime.Annotation;
    this.assertException(() => observe(state.typo), TypeError, /typo/);
    this.assertException(() => handles(state.a), TypeError, /declared action/);
    this.assertException(() => observe(state.a, bibliograph.declare.state("other", { a: {} }).a), TypeError, /same name/);
    class Missing {
      static annotations = { show: observe(state.a) };
    }
    this.assertException(() => read(Missing), TypeError, /no method "show"/);
  }
}
