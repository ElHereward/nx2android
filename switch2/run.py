# Runs this folder's porter: python switch2/run.py <porter's arguments>, as ../porter/switch2.py calls it. In the bundle the executable holds nx2android's own porter
# package under the same name, which would be found first: a finder ahead of it looks for porter in this folder only.
import importlib.machinery, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


class Here:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.partition('.')[0] != 'porter': return None
        return importlib.machinery.PathFinder.find_spec(name, [HERE] if path is None else path)


if __name__ == '__main__':
    sys.meta_path.insert(0, Here); sys.path.insert(0, HERE)
    from porter.cli import main
    sys.exit(main(sys.argv[1:]))
