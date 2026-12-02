import java.nio.IntBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Random;
import org.lwjgl.BufferUtils;
import org.lwjgl.opengl.GL;
import static org.lwjgl.glfw.GLFW.*;
import static org.lwjgl.opengl.GL43C.*;

public final class ShadowFilterProbe {
    public static void main(String[] args) throws Exception {
        if (!glfwInit()) throw new IllegalStateException("GLFW initialization failed");
        glfwWindowHint(GLFW_VISIBLE, GLFW_FALSE);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 4);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
        glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
        long window = glfwCreateWindow(32, 32, "Shadow filter probe", 0, 0);
        if (window == 0) throw new IllegalStateException("OpenGL context unavailable");
        try {
            glfwMakeContextCurrent(window);
            GL.createCapabilities();
            int shader = glCreateShader(GL_COMPUTE_SHADER);
            glShaderSource(shader, Files.readString(Path.of(args[0])));
            glCompileShader(shader);
            if (glGetShaderi(shader, GL_COMPILE_STATUS) == 0) throw new IllegalStateException(glGetShaderInfoLog(shader));
            int program = glCreateProgram();
            glAttachShader(program, shader);
            glLinkProgram(program);
            if (glGetProgrami(program, GL_LINK_STATUS) == 0) throw new IllegalStateException(glGetProgramInfoLog(program));
            glUseProgram(program);
            glUniform1i(glGetUniformLocation(program, "shadowtex0"), 0);
            int buffer = glGenBuffers();
            glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
            glBufferData(GL_SHADER_STORAGE_BUFFER, 8, GL_DYNAMIC_READ);
            glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, buffer);
            int checks = 0;
            float maxError = 0;
            for (int[] size : new int[][]{{32,32},{63,47},{257,129},{4096,4096}}) {
                int texture = glGenTextures();
                glBindTexture(GL_TEXTURE_2D, texture);
                glTexStorage2D(GL_TEXTURE_2D, 1, GL_R32F, size[0], size[1]);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
                float[] depths = new float[size[0] * size[1]];
                Random random = new Random(20261129);
                for (int index = 0; index < depths.length; index++) depths[index] = random.nextFloat();
                glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, size[0], size[1], GL_RED, GL_FLOAT, depths);
                glBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, new int[]{0,0});
                glDispatchCompute(1024, 1, 1);
                glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
                IntBuffer result = BufferUtils.createIntBuffer(2);
                glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, result);
                maxError = Math.max(maxError, Float.intBitsToFloat(result.get(1)));
                if (result.get(0) != 0 || glGetError() != 0)
                    throw new IllegalStateException("Shadow filter mismatch at " + size[0] + "x" + size[1]
                        + ": failures=" + result.get(0) + " maxError=" + maxError);
                checks += 65536;
                glDeleteTextures(texture);
            }
            String report = "{\"checks\":" + checks + ",\"maxAbsoluteError\":" + maxError
                + ",\"GLerror\":0,\"renderer\":\"" + glGetString(GL_RENDERER)
                + "\",\"scope\":\"Production receiver plane PCF variants; random depths, gradients, pixel centers and borders; repeat sampler exposes incorrect edge handling\"}\n";
            Files.writeString(Path.of(args[1]), report);
            System.out.print(report);
            glDeleteBuffers(buffer);
            glDeleteProgram(program);
            glDeleteShader(shader);
        } finally {
            glfwDestroyWindow(window);
            glfwTerminate();
        }
    }
}
